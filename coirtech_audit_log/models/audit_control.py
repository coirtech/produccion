# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class AuditControlSettings(models.TransientModel):
    _name = 'audit.control.settings'
    _description = 'Control General de Auditoría COIRTECH'

    audit_enabled = fields.Boolean(
        string='Registro de Auditoría Activo',
        default=True,
        help='Desactívalo temporalmente para pausar la captura de movimientos (ej. durante cargas masivas o mantenimiento).'
    )
    merge_window_seconds = fields.Integer(
        string='Agrupar movimientos del mismo documento (segundos)',
        default=60,
        required=True,
        help='Si el mismo usuario realiza varias acciones sobre el mismo documento dentro de este tiempo (ej. Modificar -> Cancelar -> Eliminar en menos de 60 s), se consolidan en 1 sola línea mostrando los procesos en el detalle. Pon 0 para no agrupar.'
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ICP = self.env['ir.config_parameter'].sudo()
        enabled_val = ICP.get_param('coirtech_audit_log.enabled', '1')
        window_val = ICP.get_param('coirtech_audit_log.merge_window_seconds', '60')
        try:
            window_int = max(0, int(window_val))
        except (ValueError, TypeError):
            window_int = 60
        res.update({
            'audit_enabled': str(enabled_val).lower() in ('1', 'true', 'yes'),
            'merge_window_seconds': window_int,
        })
        return res

    def action_save_settings(self):
        self.ensure_one()
        if not self.env.user.has_group('coirtech_audit_log.group_coirtech_audit_admin'):
            raise AccessError(_('Solo administradores de auditoría pueden cambiar esta configuración.'))

        ICP = self.env['ir.config_parameter'].sudo()
        prev_enabled = str(ICP.get_param('coirtech_audit_log.enabled', '1')).lower() in ('1', 'true', 'yes')
        prev_window = ICP.get_param('coirtech_audit_log.merge_window_seconds', '60')

        new_enabled = bool(self.audit_enabled)
        new_window = max(0, int(self.merge_window_seconds or 0))

        ICP.set_param('coirtech_audit_log.enabled', '1' if new_enabled else '0')
        ICP.set_param('coirtech_audit_log.merge_window_seconds', str(new_window))
        self.env.registry.clear_cache()

        # Dejar constancia inmutable de seguridad cuando se activa/desactiva o cambia la ventana
        rows = []
        if prev_enabled != new_enabled:
            rows.append({
                'label': 'Estado de captura de Auditoría',
                'old': 'Activo' if prev_enabled else 'Pausado',
                'new': 'Activo' if new_enabled else 'Pausado',
            })
        if str(prev_window) != str(new_window):
            rows.append({
                'label': 'Ventana de agrupación (segundos)',
                'old': f"{prev_window} s",
                'new': f"{new_window} s",
            })

        if rows:
            status_label = 'REACTIVADA' if new_enabled else 'PAUSADA'
            doc_title = (
                f"Auditoría {status_label} manualmente"
                if prev_enabled != new_enabled
                else "Ajuste de configuración de Auditoría"
            )
            self.env['audit.log'].sudo()._log_event(
                action_type='permission',
                module_name='Auditoría / Control',
                model_name='audit.control.settings',
                res_id=0,
                res_name=doc_title,
                rows=rows,
                retention_category='critical',
                force_origin='user',
                bypass_pause=True,
                no_merge=True,
            )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Configuración actualizada'),
                'message': (
                    _('El registro de auditoría está ACTIVO.')
                    if new_enabled
                    else _('El registro de auditoría ha sido PAUSADO.')
                ),
                'type': 'success' if new_enabled else 'warning',
                'sticky': False,
            }
        }
