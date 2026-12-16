# -*- coding: utf-8 -*-
import base64
import csv
import gzip
import io
import json
from datetime import timedelta
from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.http import request


SENSITIVE_KEYWORDS = (
    'password', 'passwd', 'secret', 'token', 'api_key', 'apikey',
    'totp', 'oauth', 'credential', 'private_key', 'signature_key'
)

ACTION_LABELS = {
    'create': 'Creación',
    'write': 'Modificación',
    'unlink': 'Eliminación',
    'confirm': 'Confirmación',
    'validate': 'Validación',
    'cancel': 'Cancelación',
    'archive': 'Archivar',
    'unarchive': 'Desarchivar',
    'send_email': 'Enviar correo',
    'payment': 'Registrar pago',
    'login': 'Iniciar sesión',
    'logout': 'Cerrar sesión',
    'export': 'Exportar',
    'import': 'Importar',
    'permission': 'Cambiar permisos',
    'print': 'Imprimir PDF',
    'print_qr': 'Imprimir QR',
}

# Prioridad al consolidar varios procesos en una sola línea (ej. Modificar -> Cancelar -> Eliminar => Eliminación)
ACTION_PRIORITY = {
    'print': 10,
    'print_qr': 45,
    'login': 15,
    'logout': 15,
    'export': 20,
    'import': 25,
    'write': 30,
    'create': 40,
    'send_email': 50,
    'archive': 55,
    'unarchive': 55,
    'confirm': 70,
    'validate': 75,
    'payment': 80,
    'permission': 85,
    'cancel': 90,
    'unlink': 100,
}

RETENTION_PRIORITY = {
    'high_volume': 1,
    'standard': 2,
    'critical': 3,
}


class AuditLog(models.Model):
    _name = 'audit.log'
    _description = 'Bitácora de Auditoría de Usuarios'
    _order = 'create_date desc, id desc'
    _rec_name = 'res_name'

    create_date = fields.Datetime(string='Fecha y Hora', readonly=True, index=True)
    user_id = fields.Many2one('res.users', string='Usuario', readonly=True, index=True, ondelete='set null')
    user_name = fields.Char(string='Nombre de Usuario', readonly=True)
    origin_type = fields.Selection([
        ('user', 'Usuario'),
        ('auto', 'Automático'),
    ], string='Origen', default='user', required=True, readonly=True, index=True)

    action_type = fields.Selection(
        list(ACTION_LABELS.items()),
        string='Acción',
        required=True,
        readonly=True,
        index=True,
    )

    steps_count = fields.Integer(
        string='Procesos',
        default=1,
        readonly=True,
        help='Cantidad de procesos agrupados en este movimiento.'
    )

    module_name = fields.Char(string='Módulo', readonly=True, index=True)
    model_name = fields.Char(string='Modelo técnico', readonly=True)
    res_id = fields.Integer(string='ID Registro', readonly=True)
    res_name = fields.Char(string='Documento / Registro', readonly=True, index=True)
    ip_address = fields.Char(string='Dirección IP', readonly=True)
    company_id = fields.Many2one('res.company', string='Empresa', readonly=True, index=True)

    retention_category = fields.Selection([
        ('high_volume', 'Alto volumen'),
        ('standard', 'Operación diaria'),
        ('critical', 'Crítico'),
    ], string='Categoría de retención', default='standard', readonly=True)

    details = fields.Json(string='Detalles JSON', readonly=True)
    summary_text = fields.Char(
        string='Resumen de cambios',
        readonly=True,
        help='Resumen ligero en texto para búsquedas rápidas y exportación a Excel.'
    )
    details_html = fields.Html(
        string='Cambios realizados',
        compute='_compute_details_html',
        sanitize=False,
        readonly=True
    )

    def init(self):
        """Crea únicamente los 3 índices compuestos exactos para máximo rendimiento en Odoo.sh."""
        self.env.cr.execute("""
            CREATE INDEX IF NOT EXISTS idx_coirtech_audit_company_date
                ON audit_log (company_id, create_date DESC);
            CREATE INDEX IF NOT EXISTS idx_coirtech_audit_user_date
                ON audit_log (user_id, create_date DESC);
            CREATE INDEX IF NOT EXISTS idx_coirtech_audit_model_res
                ON audit_log (model_name, res_id);
        """)

    # -------------------------------------------------------------------------
    # INMUTABILIDAD ESTRICTA
    # -------------------------------------------------------------------------
    def write(self, vals):
        if not self.env.context.get('_coirtech_audit_internal_merge'):
            raise UserError(_('Por seguridad, el historial de auditoría es inmutable y no puede modificarse.'))
        return super().write(vals)

    def unlink(self):
        if not self.env.context.get('_coirtech_audit_cron_purge'):
            raise UserError(_('Por seguridad, el historial de auditoría no puede eliminarse desde la interfaz.'))
        return super().unlink()

    # -------------------------------------------------------------------------
    # DESCARGA DIRECTA EN PDF
    # -------------------------------------------------------------------------
    def action_print_pdf(self):
        return self.env.ref('coirtech_audit_log.action_report_coirtech_audit_log').report_action(self)

    def _get_normalized_steps(self):
        """Devuelve la lista cronológica de procesos guardados en el JSON."""
        self.ensure_one()
        data = self.details or {}
        if data.get('steps'):
            return data['steps']
        rows = data.get('rows') or []
        dt_str = fields.Datetime.context_timestamp(self, self.create_date).strftime('%H:%M:%S') if self.create_date else ''
        return [{
            'action_type': self.action_type,
            'action_label': ACTION_LABELS.get(self.action_type, self.action_type or ''),
            'time': dt_str,
            'rows': rows,
        }]

    # -------------------------------------------------------------------------
    # RENDERIZADO DE TABLA DETALLADA (SOPORTA 1 O VARIOS PROCESOS AGRUPADOS)
    # -------------------------------------------------------------------------
    def _render_rows_table_html(self, rows):
        if not rows:
            return '<div class="text-muted fst-italic py-1">Sin campos adicionales que mostrar en este proceso.</div>'
        body_parts = []
        for row in rows:
            label = escape(str(row.get('label', '')))
            old_val = escape(str(row.get('old', '—')))
            new_val = escape(str(row.get('new', '—')))
            body_parts.append(
                f'<tr>'
                f'<td class="fw-semibold">{label}</td>'
                f'<td class="text-muted">{old_val}</td>'
                f'<td class="fw-medium text-dark">{new_val}</td>'
                f'</tr>'
            )
        return (
            '<div class="table-responsive">'
            '<table class="table table-sm table-bordered table-striped align-middle mb-0 coirtech-audit-detail-table">'
            '<thead class="table-light">'
            '<tr>'
            '<th style="width: 28%;">Campo</th>'
            '<th style="width: 36%;">Valor anterior</th>'
            '<th style="width: 36%;">Valor nuevo</th>'
            '</tr>'
            '</thead>'
            f'<tbody>{"".join(body_parts)}</tbody>'
            '</table>'
            '</div>'
        )

    @api.depends('details', 'action_type')
    def _compute_details_html(self):
        badge_map = {
            'create': 'text-bg-success',
            'confirm': 'text-bg-success',
            'validate': 'text-bg-success',
            'payment': 'text-bg-success',
            'write': 'text-bg-info',
            'send_email': 'text-bg-info',
            'login': 'text-bg-info',
            'logout': 'text-bg-info',
            'print': 'text-bg-info',
            'print_qr': 'text-bg-info',
            'archive': 'text-bg-warning',
            'unarchive': 'text-bg-warning',
            'export': 'text-bg-warning',
            'import': 'text-bg-warning',
            'permission': 'text-bg-warning',
            'unlink': 'text-bg-danger',
            'cancel': 'text-bg-danger',
        }
        for rec in self:
            steps = rec._get_normalized_steps()
            if len(steps) <= 1:
                only_rows = steps[0].get('rows', []) if steps else []
                rec.details_html = Markup(rec._render_rows_table_html(only_rows))
                continue

            blocks = []
            for idx, step in enumerate(steps, start=1):
                act_code = step.get('action_type', '')
                act_lbl = escape(str(step.get('action_label') or ACTION_LABELS.get(act_code, act_code)))
                step_time = escape(str(step.get('time') or ''))
                badge_cls = badge_map.get(act_code, 'text-bg-secondary')
                time_html = f'<span class="text-muted small ms-2">({step_time})</span>' if step_time else ''
                table_html = rec._render_rows_table_html(step.get('rows') or [])
                blocks.append(
                    f'<div class="mb-3 border rounded p-2 bg-white">'
                    f'<div class="d-flex align-items-center mb-2">'
                    f'<span class="fw-bold me-2">Proceso {idx}:</span>'
                    f'<span class="badge rounded-pill {badge_cls}">{act_lbl}</span>'
                    f'{time_html}'
                    f'</div>'
                    f'{table_html}'
                    f'</div>'
                )
            rec.details_html = Markup("".join(blocks))

    # -------------------------------------------------------------------------
    # KPIs DINÁMICOS PARA EL ENCABEZADO DE LA LISTA
    # -------------------------------------------------------------------------
    @api.model
    def get_audit_kpis(self, domain=None):
        if not self.env.user.has_group('coirtech_audit_log.group_coirtech_audit_admin'):
            raise AccessError(_('Acceso exclusivo para administradores autorizados.'))

        dom = list(domain or [])
        total_moves = self.search_count(dom)
        deletions = self.search_count(dom + [('action_type', '=', 'unlink')])

        user_groups = self._read_group(
            dom + [('origin_type', '=', 'user'), ('user_id', '!=', False)],
            groupby=['user_id'],
        )
        active_users = len(user_groups)
        cfg = self.env['audit.rule']._get_runtime_config()

        return {
            'total_moves': total_moves,
            'active_users': active_users,
            'deletions': deletions,
            'audit_enabled': cfg.get('enabled', True),
        }

    # -------------------------------------------------------------------------
    # UTILIDADES DE REGISTRO LIGERO, PAUSA Y AGRUPACIÓN EN VENTANA DE TIEMPO
    # -------------------------------------------------------------------------
    @api.model
    def _get_client_ip(self):
        try:
            if request and getattr(request, 'httprequest', None):
                xff = request.httprequest.headers.get('X-Forwarded-For')
                if xff:
                    return xff.split(',')[0].strip()[:45]
                return (request.httprequest.remote_addr or '')[:45]
        except Exception:
            pass
        return False

    @api.model
    def _detect_origin_and_user(self):
        uid = self.env.uid or self.env.user.id
        odoobot = self.env.ref('base.user_root', raise_if_not_found=False)
        is_cron = bool(self.env.context.get('cron_id') or self.env.context.get('ir_cron'))
        has_http = False
        try:
            has_http = bool(request and getattr(request, 'httprequest', None))
        except Exception:
            has_http = False

        if is_cron or (odoobot and uid == odoobot.id) or not has_http:
            origin = 'auto'
        else:
            origin = 'user'

        user = self.env['res.users'].sudo().browse(uid).exists()
        user_name = user.name if user else 'Sistema (Cron)'
        if origin == 'auto' and odoobot and uid == odoobot.id:
            user_name = 'Sistema (Bot / Automático)'
        return user, user_name, origin

    @api.model
    def _is_sensitive_field(self, field_name):
        fname = (field_name or '').lower()
        return any(k in fname for k in SENSITIVE_KEYWORDS)

    @api.model
    def _build_summary_from_rows(self, action_type, rows):
        summary_items = []
        for r in (rows or [])[:4]:
            lbl = r.get('label', '')
            new_v = r.get('new', '')
            old_v = r.get('old', '')
            if action_type == 'unlink':
                summary_items.append(f"{lbl}: {old_v}")
            elif old_v and old_v != '—':
                summary_items.append(f"{lbl}: {old_v} -> {new_v}")
            else:
                summary_items.append(f"{lbl}: {new_v}")
        return " | ".join(summary_items)

    @api.model
    def _log_event(self, *, action_type, module_name, model_name=False, res_id=0,
                   res_name='', company_id=False, rows=None, retention_category='standard',
                   force_origin=None, force_user=None, bypass_pause=False, no_merge=False):
        """
        Registra o consolida un movimiento en audit.log dentro de un savepoint.
        Si el mismo usuario opera el mismo documento dentro de merge_window_seconds,
        agrupa el nuevo proceso en la misma fila.
        """
        if self.env.context.get('skip_audit_log'):
            return
        if not getattr(self.env.registry, 'ready', True):
            return

        try:
            cfg = self.env['audit.rule']._get_runtime_config()
            if not bypass_pause and not cfg.get('enabled', True):
                return

            with self.env.cr.savepoint():
                user, user_name, origin = self._detect_origin_and_user()
                if force_user:
                    user = force_user
                    user_name = force_user.name
                if force_origin:
                    origin = force_origin

                comp_id = company_id or (self.env.company.id if self.env.company else False)
                rows = rows or []
                now_dt = fields.Datetime.now()
                local_dt = fields.Datetime.context_timestamp(self, now_dt)
                time_str = local_dt.strftime('%H:%M:%S')

                new_step = {
                    'action_type': action_type,
                    'action_label': ACTION_LABELS.get(action_type, action_type),
                    'time': time_str,
                    'rows': rows,
                }

                merge_seconds = cfg.get('merge_window_seconds', 60)
                existing_log = False
                if (
                    not no_merge
                    and merge_seconds > 0
                    and model_name
                    and res_id
                    and action_type not in ('login', 'logout', 'export', 'import')
                ):
                    cutoff_dt = now_dt - timedelta(seconds=merge_seconds)
                    merge_domain = [
                        ('model_name', '=', model_name),
                        ('res_id', '=', res_id),
                        ('origin_type', '=', origin),
                        ('create_date', '>=', cutoff_dt),
                    ]
                    if user:
                        merge_domain.append(('user_id', '=', user.id))
                    existing_log = self.sudo().search(merge_domain, order='create_date desc, id desc', limit=1)

                if existing_log:
                    prev_steps = existing_log._get_normalized_steps()
                    prev_steps.append(new_step)

                    # Determinar la acción principal a mostrar en la fila
                    best_action = existing_log.action_type
                    if ACTION_PRIORITY.get(action_type, 0) >= ACTION_PRIORITY.get(best_action, 0):
                        best_action = action_type

                    best_retention = existing_log.retention_category
                    if RETENTION_PRIORITY.get(retention_category, 0) > RETENTION_PRIORITY.get(best_retention, 0):
                        best_retention = retention_category

                    step_names = " -> ".join(s.get('action_label', '') for s in prev_steps)
                    last_summary = self._build_summary_from_rows(action_type, rows)
                    merged_summary = f"[{step_names}] {last_summary}"[:250]

                    update_vals = {
                        'action_type': best_action,
                        'retention_category': best_retention,
                        'steps_count': len(prev_steps),
                        'details': {'steps': prev_steps},
                        'summary_text': merged_summary,
                    }
                    if res_name and (not existing_log.res_name or existing_log.res_name.startswith(model_name)):
                        update_vals['res_name'] = res_name[:180]

                    existing_log.sudo().with_context(
                        _coirtech_audit_internal_merge=True,
                        skip_audit_log=True,
                    ).write(update_vals)
                else:
                    summary_text = self._build_summary_from_rows(action_type, rows)[:250]
                    self.sudo().with_context(skip_audit_log=True).create({
                        'user_id': user.id if user else False,
                        'user_name': user_name,
                        'origin_type': origin,
                        'action_type': action_type,
                        'steps_count': 1,
                        'module_name': module_name,
                        'model_name': model_name or '',
                        'res_id': res_id or 0,
                        'res_name': (res_name or '')[:180],
                        'ip_address': self._get_client_ip() or '',
                        'company_id': comp_id,
                        'retention_category': retention_category,
                        'details': {'steps': [new_step]},
                        'summary_text': summary_text,
                    })
        except Exception:
            # Nunca interrumpir la operación principal del usuario
            pass

    # -------------------------------------------------------------------------
    # RETENCIÓN Y ARCHIVADO COMPRIMIDO (.CSV.GZ) POR LOTES PARA ODOO.SH
    # -------------------------------------------------------------------------
    @api.model
    def _cron_archive_and_purge_logs(self, batch_size=5000):
        now = fields.Datetime.now()
        cutoffs = {
            'high_volume': now - timedelta(days=90),
            'standard': now - timedelta(days=365),
            'critical': now - timedelta(days=730),
        }

        domain = [
            '|', '|',
            '&', ('retention_category', '=', 'high_volume'), ('create_date', '<', cutoffs['high_volume']),
            '&', ('retention_category', '=', 'standard'), ('create_date', '<', cutoffs['standard']),
            '&', ('retention_category', '=', 'critical'), ('create_date', '<', cutoffs['critical']),
        ]

        expired_logs = self.sudo().search(domain, order='create_date asc', limit=batch_size)
        if not expired_logs:
            return True

        csv_buffer = io.StringIO()
        writer = csv.writer(csv_buffer)
        writer.writerow([
            'Fecha_Hora', 'Usuario', 'Origen', 'Accion', 'Procesos', 'Modulo',
            'Modelo', 'ID_Registro', 'Documento', 'IP', 'Empresa', 'Detalle_JSON'
        ])

        for log in expired_logs:
            writer.writerow([
                fields.Datetime.to_string(log.create_date),
                log.user_name or '',
                log.origin_type or '',
                log.action_type or '',
                log.steps_count or 1,
                log.module_name or '',
                log.model_name or '',
                log.res_id or 0,
                log.res_name or '',
                log.ip_address or '',
                log.company_id.name if log.company_id else '',
                json.dumps(log.details or {}, ensure_ascii=False),
            ])

        raw_bytes = csv_buffer.getvalue().encode('utf-8')
        gz_bytes = gzip.compress(raw_bytes, compresslevel=9)

        date_from = expired_logs[0].create_date
        date_to = expired_logs[-1].create_date
        filename = f"auditoria_coirtech_{fields.Date.today().strftime('%Y_%m_%d')}_{len(expired_logs)}.csv.gz"

        archive = self.env['audit.archive'].sudo().with_context(skip_audit_log=True).create({
            'name': filename,
            'records_count': len(expired_logs),
            'date_from': date_from,
            'date_to': date_to,
            'file_data': base64.b64encode(gz_bytes),
        })

        if archive and archive.file_data:
            expired_logs.sudo().with_context(
                _coirtech_audit_cron_purge=True,
                skip_audit_log=True
            ).unlink()
        return True
