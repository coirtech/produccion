# -*- coding: utf-8 -*-
from odoo import api, SUPERUSER_ID


DEFAULT_AUDIT_MODELS = [
    ('res.partner', 'Contactos', True, 'standard'),
    ('product.template', 'Inventario / Productos', False, 'standard'),
    ('product.product', 'Inventario / Variantes', False, 'standard'),
    ('sale.order', 'Ventas', True, 'standard'),
    ('purchase.order', 'Compras', True, 'standard'),
    ('stock.picking', 'Inventario', True, 'standard'),
    ('mrp.production', 'Fabricación', True, 'standard'),
    ('account.move', 'Contabilidad', True, 'critical'),
    ('account.payment', 'Contabilidad / Pagos', True, 'critical'),
    ('crm.lead', 'CRM', True, 'standard'),
    ('hr.employee', 'Empleados', False, 'critical'),
    ('hr.attendance', 'Asistencias', False, 'high_volume'),
    ('hr.expense', 'Gastos', False, 'standard'),
    ('fleet.vehicle', 'Flotilla', False, 'standard'),
    ('res.users', 'Configuración / Usuarios', False, 'critical'),
    ('res.company', 'Configuración / Empresas', False, 'critical'),
    ('res.config.settings', 'Configuración', False, 'critical'),
]


def post_init_hook(env_or_cr, registry=None):
    """Configura parámetros iniciales, permisos de administrador y reglas de módulos instalados."""
    if registry is not None:
        env = api.Environment(env_or_cr, SUPERUSER_ID, {})
    else:
        env = env_or_cr

    # 1. Parámetros generales por defecto
    ICP = env['ir.config_parameter'].sudo()
    if not ICP.get_param('coirtech_audit_log.enabled'):
        ICP.set_param('coirtech_audit_log.enabled', '1')
    if not ICP.get_param('coirtech_audit_log.merge_window_seconds'):
        ICP.set_param('coirtech_audit_log.merge_window_seconds', '60')

    # 2. Asignar grupo de Auditoría a los Administradores del Sistema (compatible Odoo 18/19)
    audit_group = env.ref('coirtech_audit_log.group_coirtech_audit_admin', raise_if_not_found=False)
    system_group = env.ref('base.group_system', raise_if_not_found=False)
    if audit_group and system_group:
        if 'implied_ids' in system_group._fields:
            system_group.sudo().write({'implied_ids': [(4, audit_group.id)]})
        admin_user = env.ref('base.user_admin', raise_if_not_found=False)
        root_user = env.ref('base.user_root', raise_if_not_found=False)
        for usr in (admin_user, root_user):
            if not usr:
                continue
            if 'group_ids' in usr._fields:
                usr.sudo().write({'group_ids': [(4, audit_group.id)]})
            elif 'groups_id' in usr._fields:
                usr.sudo().write({'groups_id': [(4, audit_group.id)]})

    # 3. Precargar reglas de auditoría solo para módulos instalados
    IrModel = env['ir.model'].sudo()
    AuditRule = env['audit.rule'].sudo()

    for model_name, label, auto_create, retention in DEFAULT_AUDIT_MODELS:
        ir_model = IrModel.search([('model', '=', model_name)], limit=1)
        if not ir_model:
            continue
        existing = AuditRule.search([('model_id', '=', ir_model.id)], limit=1)
        if not existing:
            AuditRule.create({
                'name': f"{label} ({model_name})",
                'module_label': label,
                'model_id': ir_model.id,
                'active': True,
                'log_create': True,
                'log_write': True,
                'log_unlink': True,
                'log_auto_create': auto_create,
                'retention_category': retention,
            })
