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

        override_qty = None
        raw_qty = kwargs.get('qty')
        raw_sig = kwargs.get('sig')
        if raw_qty and raw_sig:
            try:
                qty_val = float(raw_qty)
                b_idx = int(kwargs.get('b') or 0)
                b_tot = int(kwargs.get('t') or 0)
            except (ValueError, TypeError):
                return request.render('mrp_qr_public_traceability.qr_traceability_not_found', status=404)

            if qty_val <= 0 or not lot._verify_bulto_qr_signature(qty_val, b_idx, b_tot, raw_sig):
                return request.render('mrp_qr_public_traceability.qr_traceability_not_found', status=404)

            override_qty = qty_val

        trace_data = lot._get_public_traceability_data(override_qty=override_qty)
        return request.render('mrp_qr_public_traceability.qr_traceability_public_page', {
            'lot': lot,
            'data': trace_data,
        })
