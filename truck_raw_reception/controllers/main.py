import json
import logging
from odoo import SUPERUSER_ID, http
from odoo.http import request

_logger = logging.getLogger(__name__)


class PublicTruckReceptionController(http.Controller):

    def _parse_json_body(self):
        try:
            raw = request.httprequest.get_data(as_text=True) or '{}'
            return json.loads(raw)
        except Exception:
            return {}

    def _get_employee_by_pin(self, pin):
        pin = (pin or '').strip()
        if not pin:
            return request.env['hr.employee']
        su_env = request.env(user=SUPERUSER_ID)
        return su_env['hr.employee'].search([('pin', '=', pin), ('active', '=', True)], limit=1)

    @http.route('/anden/recepcion', type='http', auth='public', website=False)
    def public_scanner_page(self, **kwargs):
        return request.render('truck_raw_reception.public_truck_scanner_template', {})

    @http.route('/anden/api/auth', type='http', auth='public', methods=['POST'], csrf=False)
    def api_auth_pin(self, **kwargs):
        data = self._parse_json_body()
        employee = self._get_employee_by_pin(data.get('pin'))
        if not employee:
            return request.make_json_response({'error': 'PIN incorrecto o empleado inactivo.'})

        return request.make_json_response({
            'employee_id': employee.id,
            'employee_name': employee.name,
        })

    @http.route('/anden/api/scan', type='http', auth='public', methods=['POST'], csrf=False)
    def api_scan_barcode(self, **kwargs):
        try:
            data = self._parse_json_body()
            employee = self._get_employee_by_pin(data.get('pin'))
            if not employee:
                return request.make_json_response({'error': 'Sesión expirada o no autorizada.'})

            barcode = (data.get('barcode') or '').strip()
            res = request.env['truck.reception'].sudo().get_po_by_product_barcode(barcode)
            return request.make_json_response(res)
        except Exception as exc:
            _logger.exception("Error escaneando código en andén")
            return request.make_json_response({'error': f'Error al consultar código: {str(exc)}'})

    @http.route('/anden/api/validate', type='http', auth='public', methods=['POST'], csrf=False)
    def api_validate_receipt(self, **kwargs):
        try:
            data = self._parse_json_body()
            employee = self._get_employee_by_pin(data.get('pin'))
            if not employee:
                return request.make_json_response({'error': 'PIN inválido. Vuelve a iniciar sesión.'})

            res = request.env['truck.reception'].sudo().validate_truck_receipt(
                po_id=data.get('po_id'),
                picking_id=data.get('picking_id'),
                product_id=data.get('product_id'),
                qty_received=data.get('qty_received'),
                lot_name=data.get('lot_name'),
                warehouse_id=data.get('warehouse_id'),
                truck_plate=data.get('truck_plate'),
                trailer_box=data.get('trailer_box'),
                driver_name=data.get('driver_name'),
                driver_phone=data.get('driver_phone'),
                seal_number=data.get('seal_number'),
                carrier_line=data.get('carrier_line'),
                evidence_image=data.get('evidence_image'),
                employee_id=employee.id,
            )
            return request.make_json_response(res)
        except Exception as exc:
            _logger.exception("Error validando recepción en andén")
            request.env.cr.rollback()
            return request.make_json_response({'error': f'No se pudo validar la recepción: {str(exc)}'})
