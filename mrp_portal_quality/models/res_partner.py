from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    x_allow_mrp_quality_portal = fields.Boolean(
        string='Acceso Portal Calidad (Fabricación)',
        help='Permite a este usuario externo ver las órdenes de fabricación agrupadas por empresa y cliente para capturar calidad.',
    )
    x_quality_company_ids = fields.Many2many(
        'res.company',
        'res_partner_mrp_quality_company_rel',
        'partner_id',
        'company_id',
        string='Empresas permitidas',
        help='Dejar vacío para permitir ver órdenes de todas las empresas.',
    )
    x_quality_client_ids = fields.Many2many(
        'res.partner',
        'res_partner_mrp_quality_client_rel',
        'inspector_id',
        'client_id',
        string='Clientes permitidos',
        help='Dejar vacío para permitir ver órdenes de todos los clientes.',
    )
