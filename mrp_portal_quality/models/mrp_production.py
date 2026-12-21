from urllib.parse import quote
from odoo import fields, models


class MrpProduction(models.Model):
    _name = 'mrp.production'
    _inherit = ['mrp.production', 'portal.mixin']

    # Reemplaza o adapta este campo si ya tienes uno creado para Calidad
    x_quality_notes = fields.Text(
        string='Resultado / Notas de Calidad',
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
        """Botón auxiliar para asegurar que el token exista en órdenes antiguas."""
        for order in self:
            order._portal_ensure_token()
        return True
