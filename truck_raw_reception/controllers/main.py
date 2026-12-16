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
        response = request.render('truck_raw_reception.public_truck_scanner_template', {})
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        return response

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
                expiration_date=data.get('expiration_date'),
                warehouse_id=data.get('warehouse_id'),
                truck_plate=data.get('truck_plate'),
                yard_location=data.get('yard_location'),
                truck_code=data.get('truck_code'),
                load_capacity_m3=data.get('load_capacity_m3'),
                maturation_time=data.get('maturation_time'),
                entry_time=data.get('entry_time'),
                driver_name=data.get('driver_name'),
                evidence_image=data.get('evidence_image'),
                employee_id=employee.id,
                client_tz=data.get('client_tz'),
            )
            return request.make_json_response(res)
        except Exception as exc:
            _logger.exception("Error validando recepción en andén")
            request.env.cr.rollback()
            return request.make_json_response({'error': f'No se pudo validar la recepción: {str(exc)}'})

    @http.route('/anden/api/report', type='http', auth='public', methods=['POST'], csrf=False)
    def api_download_delivery_pdf(self, **kwargs):
        try:
            data = self._parse_json_body()
            employee = self._get_employee_by_pin(data.get('pin'))
            if not employee:
                return request.make_json_response({'error': 'PIN inválido o sesión expirada.'}, status=403)

            log_id = int(data.get('log_id') or 0)
            base_su = request.env(user=SUPERUSER_ID)
            log_record = base_su['truck.reception'].browse(log_id)
            if not log_record.exists() or not log_record.picking_id.exists():
                return request.make_json_response({'error': 'No se encontró la recepción solicitada.'}, status=404)

            picking = log_record.picking_id
            company_id = picking.company_id.id
            su_env = request.env(user=SUPERUSER_ID, context=dict(
                request.env.context,
                allowed_company_ids=[company_id],
                company_id=company_id,
            ))
            picking = picking.with_env(su_env)

            if 'show_truck_info_pdf' in data:
                picking.write({'show_truck_info_pdf': bool(data.get('show_truck_info_pdf'))})

            pdf_content, _ = su_env['ir.actions.report']._render_qweb_pdf(
                'stock.action_report_delivery',
                res_ids=[picking.id],
            )

            safe_name = (picking.name or f'Recepcion_{picking.id}').replace('/', '_')
            filename = f"Nota_Recepcion_{safe_name}.pdf"
            headers = [
                ('Content-Type', 'application/pdf'),
                ('Content-Length', str(len(pdf_content))),
                ('Content-Disposition', f'attachment; filename="{filename}"'),
                ('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0'),
            ]
            return request.make_response(pdf_content, headers=headers)
        except Exception as exc:
            _logger.exception("Error generando PDF de recibo en andén")
            return request.make_json_response({'error': f'No se pudo generar el PDF: {str(exc)}'}, status=500)
