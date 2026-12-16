# -*- coding: utf-8 -*-
from odoo import api, models


IGNORED_MODELS = {
    'audit.log', 'audit.rule', 'audit.archive', 'audit.control.settings',
    'bus.bus', 'ir.logging', 'ir.attachment', 'ir.cron', 'ir.cron.progress',
    'mail.message', 'mail.followers', 'mail.notification', 'mail.tracking.value',
    'ir.ui.view', 'ir.model.data', 'ir.config_parameter', 'web_tour.tour',
}

IGNORED_TECHNICAL_FIELDS = {
    'id', 'create_uid', 'create_date', 'write_uid', 'write_date',
    '__last_update', 'display_name', 'message_ids', 'message_follower_ids',
    'message_partner_ids', 'activity_ids', 'message_main_attachment_id',
    'access_token', 'access_url', 'access_warning',
}

CONFIRM_STATES = {'sale', 'purchase', 'confirmed', 'progress', 'in_progress', 'to_close'}
VALIDATE_STATES = {'done', 'posted', 'validated', 'paid', 'in_payment'}
CANCEL_STATES = {'cancel', 'cancelled'}


class BaseAuditExtension(models.AbstractModel):
    _inherit = 'base'

    def _audit_get_rule(self):
        if self._name in IGNORED_MODELS or self._transient:
            return None
        if self.env.context.get('skip_audit_log'):
            return None
        if not getattr(self.env.registry, 'ready', True):
            return None
        try:
            cfg = self.env['audit.rule']._get_runtime_config()
            if not cfg.get('enabled', True):
                return None
            rules_map = self.env['audit.rule']._get_active_rules_map()
            return rules_map.get(self._name)
        except Exception:
            return None

    def _audit_resolve_spanish_lang(self):
        """Prioriza el idioma Español instalado en Odoo (ej. es_MX, es_ES, es_419) para traducir etiquetas."""
        for candidate in (self.env.user.lang, self.env.lang):
            if candidate and candidate.startswith('es'):
                return candidate
        try:
            es_lang = self.env['res.lang'].sudo().search(
                [('code', '=like', 'es%'), ('active', '=', True)], limit=1
            )
            if es_lang:
                return es_lang.code
        except Exception:
            pass
        return self.env.user.lang or self.env.lang or 'es_MX'

    def _audit_get_fields_meta(self, field_names):
        """Obtiene etiquetas y opciones de selección traducidas vía fields_get() oficial de Odoo."""
        lang = self._audit_resolve_spanish_lang()
        try:
            return self.with_context(lang=lang).fields_get(
                allfields=list(field_names),
                attributes=['string', 'selection']
            )
        except Exception:
            return {}

    def _audit_format_value(self, field, value, field_meta=None):
        ftype = field.type
        if ftype == 'boolean':
            return 'Sí' if value else 'No'
        if not value:
            return '—'
        if ftype == 'binary':
            return 'Archivo binario actualizado'
        if ftype == 'many2one':
            dname = getattr(value, 'display_name', False)
            return str(dname) if dname else '—'
        if ftype in ('many2many', 'one2many'):
            names = [str(n) for n in value.mapped('display_name')[:8] if n]
            extra = f" (+{len(value) - 8})" if len(value) > 8 else ""
            return (", ".join(names) + extra) if names else '—'
        if ftype == 'selection':
            sel_list = (field_meta or {}).get('selection')
            if not sel_list:
                lang = self._audit_resolve_spanish_lang()
                env_lang = self.env(context={**self.env.context, 'lang': lang})
                sel_list = field._description_selection(env_lang)
            sel_dict = dict(sel_list) if sel_list else {}
            return str(sel_dict.get(value, value))
        if ftype == 'monetary':
            return f"${value:,.2f}" if isinstance(value, (int, float)) else str(value)
        if ftype == 'float':
            return f"{value:,.2f}" if isinstance(value, (int, float)) else str(value)
        text = str(value).strip()
        if not text or text == 'False':
            return '—'
        return (text[:220] + '...') if len(text) > 220 else text

    def _audit_record_company_id(self, rec):
        rec_sudo = rec.sudo()
        if 'company_id' in rec_sudo._fields and rec_sudo.company_id:
            return rec_sudo.company_id.id
        return self.env.company.id if self.env.company else False

    def _audit_snapshot_rows(self, rec, rule, is_delete=False):
        """Toma un resumen ligero traducido al español de los campos principales del registro."""
        AuditLog = self.env['audit.log']
        rows = []
        priority_fields = [
            'name', 'display_name', 'partner_id', 'user_id', 'date_order', 'invoice_date',
            'amount_total', 'amount', 'state', 'email', 'phone', 'default_code', 'list_price',
            'company_id'
        ]
        candidate_names = [f for f in priority_fields if f in rec._fields]
        for fname, field in rec._fields.items():
            if len(candidate_names) >= 14:
                break
            if fname not in candidate_names and field.store and fname not in IGNORED_TECHNICAL_FIELDS:
                if field.type not in ('binary', 'one2many', 'html'):
                    candidate_names.append(fname)

        valid_names = [
            fn for fn in candidate_names
            if fn not in IGNORED_TECHNICAL_FIELDS
            and fn not in rule['excluded_fields']
            and not AuditLog._is_sensitive_field(fn)
        ]
        meta_map = rec._audit_get_fields_meta(valid_names)

        seen = set()
        for fname in valid_names:
            if fname in seen:
                continue
            seen.add(fname)
            field = rec._fields[fname]
            fmeta = meta_map.get(fname, {})
            rec_sudo = rec.sudo()
            val_str = rec_sudo._audit_format_value(field, rec_sudo[fname], field_meta=fmeta)
            if val_str == '—':
                continue
            label = fmeta.get('string') or field.string or fname
            if is_delete:
                rows.append({'label': label, 'old': val_str, 'new': '(Eliminado)'})
            else:
                rows.append({'label': label, 'old': '—', 'new': val_str})
            if len(rows) >= 10:
                break
        return rows

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        rule = self._audit_get_rule()
        if not rule or not rule['log_create']:
            return records

        AuditLog = self.env['audit.log']
        _user, _uname, origin = AuditLog._detect_origin_and_user()
        if origin == 'auto' and not rule['log_auto_create']:
            return records

        for rec in records:
            action = 'payment' if self._name == 'account.payment' else 'create'
            retention = 'critical' if action == 'payment' else rule['retention_category']
            rows = self._audit_snapshot_rows(rec, rule, is_delete=False)
            AuditLog._log_event(
                action_type=action,
                module_name=rule['module_label'],
                model_name=self._name,
                res_id=rec.id,
                res_name=rec.sudo().display_name or f"{self._name}#{rec.id}",
                company_id=self._audit_record_company_id(rec),
                rows=rows,
                retention_category=retention,
            )
        return records

    def write(self, vals):
        rule = self._audit_get_rule()
        if not rule or not rule['log_write'] or not vals or not self:
            return super().write(vals)

        AuditLog = self.env['audit.log']
        _user, _uname, origin = AuditLog._detect_origin_and_user()
        if origin == 'auto':
            return super().write(vals)

        tracked_fields = []
        for fname in vals.keys():
            if fname in IGNORED_TECHNICAL_FIELDS or fname in rule['excluded_fields']:
                continue
            if AuditLog._is_sensitive_field(fname):
                continue
            field = self._fields.get(fname)
            if not field:
                continue
            tracked_fields.append(field)

        if not tracked_fields:
            return super().write(vals)

        meta_map = self._audit_get_fields_meta([f.name for f in tracked_fields])

        before_map = {}
        for rec in self:
            before_map[rec.id] = {
                f.name: rec.sudo()._audit_format_value(f, rec.sudo()[f.name], field_meta=meta_map.get(f.name))
                for f in tracked_fields
            }

        res = super().write(vals)

        for rec in self:
            old_vals = before_map.get(rec.id, {})
            rows = []
            for f in tracked_fields:
                fmeta = meta_map.get(f.name, {})
                old_str = old_vals.get(f.name, '—')
                new_str = rec.sudo()._audit_format_value(f, rec.sudo()[f.name], field_meta=fmeta)
                if old_str != new_str:
                    rows.append({
                        'label': fmeta.get('string') or f.string or f.name,
                        'old': old_str,
                        'new': new_str,
                    })

            if not rows:
                continue

            action = 'write'
            retention = rule['retention_category']

            if self._name == 'res.users' and any(k in vals for k in ('groups_id', 'group_ids')):
                action = 'permission'
                retention = 'critical'

            if 'active' in vals and len(vals) == 1:
                action = 'unarchive' if vals.get('active') else 'archive'
            elif 'state' in vals:
                new_state = vals.get('state')
                if new_state in CANCEL_STATES:
                    action = 'cancel'
                    retention = 'critical'
                elif self._name == 'account.payment' and new_state in VALIDATE_STATES:
                    action = 'payment'
                    retention = 'critical'
                elif new_state in VALIDATE_STATES:
                    action = 'validate'
                elif new_state in CONFIRM_STATES:
                    action = 'confirm'

            AuditLog._log_event(
                action_type=action,
                module_name=rule['module_label'],
                model_name=self._name,
                res_id=rec.id,
                res_name=rec.sudo().display_name or f"{self._name}#{rec.id}",
                company_id=self._audit_record_company_id(rec),
                rows=rows,
                retention_category=retention,
            )

        return res

    def unlink(self):
        rule = self._audit_get_rule()
        if not rule or not rule['log_unlink'] or not self:
            return super().unlink()

        AuditLog = self.env['audit.log']
        _user, _uname, origin = AuditLog._detect_origin_and_user()
        if origin == 'auto':
            return super().unlink()

        snapshots = []
        for rec in self:
            snapshots.append({
                'res_id': rec.id,
                'res_name': rec.sudo().display_name or f"{self._name}#{rec.id}",
                'company_id': self._audit_record_company_id(rec),
                'rows': self._audit_snapshot_rows(rec, rule, is_delete=True),
            })

        res = super().unlink()

        for snap in snapshots:
            AuditLog._log_event(
                action_type='unlink',
                module_name=rule['module_label'],
                model_name=self._name,
                res_id=snap['res_id'],
                res_name=snap['res_name'],
                company_id=snap['company_id'],
                rows=snap['rows'],
                retention_category='critical',
            )
        return res
