# -*- coding: utf-8 -*-
from odoo import _, api, fields, models, tools
from odoo.exceptions import ValidationError


class AuditRule(models.Model):
    _name = 'audit.rule'
    _description = 'Regla de Auditoría COIRTECH'
    _order = 'module_label, name'

    name = fields.Char(string='Nombre de la regla', required=True)
    module_label = fields.Char(
        string='Nombre del módulo',
        required=True,
        help='Etiqueta visible en la bitácora (ej. Ventas, Compras, Inventario).'
    )
    model_id = fields.Many2one(
        'ir.model',
        string='Modelo de Odoo',
        required=True,
        ondelete='cascade',
        domain="[('transient', '=', False), ('model', 'not in', ('audit.log', 'audit.rule', 'audit.archive'))]"
    )
    model_name = fields.Char(related='model_id.model', store=True, index=True, readonly=True)
    active = fields.Boolean(string='Activo', default=True)

    log_create = fields.Boolean(string='Registrar creaciones', default=True)
    log_write = fields.Boolean(string='Registrar modificaciones y estados', default=True)
    log_unlink = fields.Boolean(string='Registrar eliminaciones', default=True)
    log_auto_create = fields.Boolean(
        string='Registrar creaciones del Bot / Automáticas',
        default=False,
        help='Si está activo, guarda cuando OdooBot o un proceso automático crea un registro importante en este modelo (ignorando modificaciones técnicas del bot).'
    )

    excluded_fields = fields.Char(
        string='Campos excluidos (separados por coma)',
        default='password,new_password,api_key,token,access_token,totp_secret,write_date,write_uid',
        help='Nombres técnicos de campos adicionales que nunca deben registrarse.'
    )

    retention_category = fields.Selection([
        ('high_volume', 'Alto volumen (3 meses - Sesiones, PDFs, Exportaciones)'),
        ('standard', 'Operación diaria (12 meses - Creaciones, Ediciones, Correos)'),
        ('critical', 'Crítico (24 meses - Eliminaciones, Permisos, Pagos, Contabilidad)'),
    ], string='Política de retención', default='standard', required=True)

    @api.constrains('model_id')
    def _check_unique_model_id(self):
        for rec in self:
            if not rec.model_id:
                continue
            dup = self.with_context(active_test=False).search([
                ('model_id', '=', rec.model_id.id),
                ('id', '!=', rec.id),
            ], limit=1)
            if dup:
                raise ValidationError(_('Ya existe una regla de auditoría para el modelo %s.') % rec.model_id.display_name)

    @api.onchange('model_id')
    def _onchange_model_id(self):
        if self.model_id and not self.name:
            self.name = self.model_id.name
        if self.model_id and not self.module_label:
            self.module_label = self.model_id.name

    @tools.ormcache()
    def _get_runtime_config(self):
        """Lee en caché RAM si la auditoría está activa y los segundos de agrupación."""
        ICP = self.env['ir.config_parameter'].sudo()
        enabled_raw = ICP.get_param('coirtech_audit_log.enabled', '1')
        window_raw = ICP.get_param('coirtech_audit_log.merge_window_seconds', '60')
        try:
            window_sec = max(0, int(window_raw))
        except (ValueError, TypeError):
            window_sec = 60
        return {
            'enabled': str(enabled_raw).lower() in ('1', 'true', 'yes'),
            'merge_window_seconds': window_sec,
        }

    @tools.ormcache()
    def _get_active_rules_map(self):
        """Mapa en caché RAM para no consultar la BD en cada operación de Odoo."""
        rules = self.sudo().search([('active', '=', True)])
        result = {}
        for r in rules:
            excluded = {
                f.strip() for f in (r.excluded_fields or '').split(',') if f.strip()
            }
            result[r.model_name] = {
                'id': r.id,
                'module_label': r.module_label,
                'log_create': r.log_create,
                'log_write': r.log_write,
                'log_unlink': r.log_unlink,
                'log_auto_create': r.log_auto_create,
                'excluded_fields': excluded,
                'retention_category': r.retention_category,
            }
        return result

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        self.env.registry.clear_cache()
        return records

    def write(self, vals):
        res = super().write(vals)
        self.env.registry.clear_cache()
        return res

    def unlink(self):
        res = super().unlink()
        self.env.registry.clear_cache()
        return res
