from urllib.parse import quote
from odoo import api, fields, models


class MrpProduction(models.Model):
    _name = 'mrp.production'
    _inherit = ['mrp.production', 'portal.mixin']

    x_quality_partner_id = fields.Many2one(
        'res.partner',
        string='Cliente',
        tracking=True,
        index=True,
    )
    x_quality_status = fields.Selection(
        [
            ('pending', 'Pendiente'),
            ('done', 'Capturado'),
        ],
        string='Estado Calidad',
        default='pending',
        tracking=True,
    )
    x_quality_ph = fields.Float(
        string='pH',
        digits=(16, 2),
        tracking=True,
    )
    x_quality_ce = fields.Float(
        string='CE',
        digits=(16, 2),
        tracking=True,
    )
    x_quality_humidity = fields.Float(
        string='Humedad (%)',
        digits=(16, 2),
        tracking=True,
    )
    x_quality_granulometry = fields.Char(
        string='Granulometría',
        tracking=True,
    )
    x_quality_moisture_retention = fields.Float(
        string='Retención de humedad (%)',
        digits=(16, 2),
        tracking=True,
    )
    x_quality_notes = fields.Text(
        string='Observaciones de Calidad',
        tracking=True,
    )
    portal_quality_url = fields.Char(
        string='Enlace Externo Calidad',
        compute='_compute_portal_quality_url',
    )
    portal_quality_qr_url = fields.Char(
        string='URL Imagen QR',
        compute='_compute_portal_quality_url',
    )

    @api.model_create_multi
    def create(self, vals_list):
        if 'sale.order' in self.env:
            SaleOrder = self.env['sale.order'].sudo()
            for vals in vals_list:
                if not vals.get('x_quality_partner_id') and vals.get('origin'):
                    so = SaleOrder.search([('name', '=', vals['origin'])], limit=1)
                    if so and so.partner_id:
                        vals['x_quality_partner_id'] = so.partner_id.id
        return super().create(vals_list)

    def _compute_access_url(self):
        super()._compute_access_url()
        for order in self:
            order.access_url = f'/my/mrp_quality/{order.id}'

    def _compute_portal_quality_url(self):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        for order in self:
            if order.id:
                token = order._portal_ensure_token()
                full_url = f"{base_url}/my/mrp_quality/{order.id}?access_token={token}"
                order.portal_quality_url = full_url
                order.portal_quality_qr_url = (
                    f"/report/barcode/?barcode_type=QR&value={quote(full_url, safe='')}&width=180&height=180"
                )
            else:
                order.portal_quality_url = False
                order.portal_quality_qr_url = False

    def action_generate_quality_link(self):
        for order in self:
            order._portal_ensure_token()
        return True
