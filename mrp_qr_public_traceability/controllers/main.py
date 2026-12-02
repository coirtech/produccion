import hmac
from odoo import http
from odoo.http import request


class MrpQrTraceabilityController(http.Controller):

    @http.route(
        ['/trazabilidad/<int:lot_id>/<string:access_token>'],
        type='http',
        auth='public',
        website=True,
        sitemap=False,
    )
    def view_public_lot_traceability(self, lot_id, access_token, **kwargs):
        lot = request.env['stock.lot'].sudo().browse(lot_id).exists()
        if not lot or not lot.qr_access_token or not hmac.compare_digest(lot.qr_access_token, access_token):
            return request.render('mrp_qr_public_traceability.qr_traceability_not_found', status=404)

        trace_data = lot._get_public_traceability_data()
        return request.render('mrp_qr_public_traceability.qr_traceability_public_page', {
            'lot': lot,
            'data': trace_data,
        })
