from odoo import http, _
from odoo.exceptions import AccessError, MissingError
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


class MrpQualityPortal(CustomerPortal):

    @http.route(['/my/mrp_quality/<int:order_id>'], type='http', auth='public', website=True, methods=['GET', 'POST'])
    def portal_mrp_quality(self, order_id, access_token=None, **post):
        try:
            order_sudo = self._document_check_access('mrp.production', order_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')

        saved = False
        if request.httprequest.method == 'POST':
            quality_val = (post.get('x_quality_notes') or '').strip()
            order_sudo.write({
                'x_quality_notes': quality_val,
            })
            order_sudo.message_post(
                body=_("Datos de Calidad actualizados desde acceso externo (QR): %s") % quality_val
            )
            saved = True

        values = {
            'order': order_sudo,
            'token': access_token,
            'saved': saved,
            'page_name': 'mrp_quality',
        }
        return request.render('mrp_portal_quality.portal_mrp_quality_page', values)
