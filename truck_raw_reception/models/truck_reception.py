import base64
from datetime import datetime, time
import logging
from markupsafe import Markup
import pytz
from odoo import SUPERUSER_ID, api, fields, models
from odoo.tools.float_utils import float_compare
from .stock_picking import (
    TRUCK_CAPACITIES,
    TRUCK_SELECTION,
    TRUCK_SHORT_CODES,
    format_capacity_m3,
)

_logger = logging.getLogger(__name__)

UTC_ALIASES = {'UTC', 'Etc/UTC', 'Etc/GMT', 'GMT', 'Universal', 'Zulu'}


class TruckReception(models.Model):
    _name = 'truck.reception'
    _description = 'Bitácora de Recepción en Andén'
    _order = 'reception_date desc, id desc'

    name = fields.Char(string='Referencia Picking', required=True, index=True)
    reception_date = fields.Datetime(
        string='Fecha y Hora',
        default=fields.Datetime.now,
        readonly=True,
        index=True,
    )
    entry_time = fields.Char(string='Hora de Recepción', readonly=True)
    exit_time = fields.Char(string='Hora de Salida', readonly=True)
    company_id = fields.Many2one(
        'res.company',
        string='Empresa',
        related='purchase_id.company_id',
        store=True,
        readonly=True,
    )
    purchase_id = fields.Many2one('purchase.order', string='Orden de Compra', readonly=True, index=True)
    partner_id = fields.Many2one(
        'res.partner',
        string='Proveedor',
        related='purchase_id.partner_id',
        store=True,
        readonly=True,
    )
    picking_id = fields.Many2one('stock.picking', string='Recepción', readonly=True, index=True)
    employee_id = fields.Many2one('hr.employee', string='Recibido por vigilancia', readonly=True)
    product_id = fields.Many2one('product.product', string='Materia Prima', readonly=True)
    lot_id = fields.Many2one('stock.lot', string='Lote', readonly=True)
    expiration_date = fields.Date(string='Fecha de Vencimiento', readonly=True)
    warehouse_id = fields.Many2one('stock.warehouse', string='Almacén', readonly=True)
    qty_received = fields.Float(string='Cantidad Recibida', readonly=True)
    uom_id = fields.Many2one('uom.uom', string='Unidad de Medida', readonly=True)
    truck_plate = fields.Char(string='Placas del Camión', readonly=True)
    yard_location = fields.Char(string='Patio', readonly=True)
    trailer_box = fields.Char(string='Caja', readonly=True)
    truck_code = fields.Selection(selection=TRUCK_SELECTION, string='Clave de Camión', readonly=True)
    load_capacity_m3 = fields.Float(string='Capacidad de Carga (m³)', digits=(12, 3), readonly=True)
    maturation_time = fields.Char(string='Tiempo de Maduración', readonly=True)
    driver_name = fields.Char(string='Chofer', readonly=True)
    driver_phone = fields.Char(string='Celular', readonly=True)
    seal_number = fields.Char(string='Sello', readonly=True)
    carrier_line = fields.Char(string='Línea', readonly=True)
    evidence_image = fields.Image(string='Foto de Evidencia', max_width=1280, max_height=1280)

    def action_print_delivery_slip(self):
        self.ensure_one()
        if not self.picking_id:
            return False
        return self.env.ref('stock.action_report_delivery').report_action(self.picking_id)

    @api.model
    def _resolve_local_tz_name(self, company, employee, client_tz=None):
        candidates = [
            (client_tz or '').strip(),
            employee.user_id.tz if (employee and employee.exists() and employee.user_id) else '',
            self.env.context.get('tz') or '',
            company.partner_id.tz if (company and company.exists() and company.partner_id) else '',
            getattr(employee, 'tz', '') if (employee and employee.exists()) else '',
        ]
        for cand in candidates:
            if cand and cand not in UTC_ALIASES and cand in pytz.all_timezones_set:
                return cand
        return 'America/Mexico_City'

    @api.model
    def _get_local_now(self, company, employee, client_tz=None):
        tz_name = self._resolve_local_tz_name(company, employee, client_tz=client_tz)
        return fields.Datetime.context_timestamp(
            self.with_context(tz=tz_name),
            fields.Datetime.now(),
        )

    @api.model
    def _find_product_by_barcode(self, barcode):
        su_env = self.env(user=SUPERUSER_ID)
        product = su_env['product.product'].search([('barcode', '=', barcode)], limit=1)
        if not product:
            tmpl = su_env['product.template'].search([('barcode', '=', barcode)], limit=1)
            if tmpl:
                product = tmpl.product_variant_id
        return product

    @api.model
    def _convert_uom_qty(self, qty, from_uom, to_uom):
        if not qty or not from_uom or not to_uom or from_uom.id == to_uom.id:
            return qty
        if hasattr(from_uom, '_compute_quantity'):
            return from_uom._compute_quantity(qty, to_uom)
        return qty

    @api.model
    def get_po_by_product_barcode(self, barcode):
        barcode = (barcode or '').strip()
        if not barcode:
            return {'error': 'El código de barras está vacío.'}

        su_env = self.env(user=SUPERUSER_ID)
        product = self._find_product_by_barcode(barcode)
        if not product:
            return {'error': f'No existe ningún producto con el código de barras: {barcode}'}

        domain = [
            ('product_id', '=', product.id),
            ('state', 'in', ('assigned', 'confirmed', 'waiting', 'partially_available')),
            ('picking_id.picking_type_code', '=', 'incoming'),
            ('picking_id.state', 'in', ('assigned', 'confirmed', 'waiting')),
            ('purchase_line_id', '!=', False),
            ('purchase_line_id.order_id.state', '=', 'purchase'),
        ]
        if 'locked' in su_env['purchase.order']._fields:
            domain.append(('purchase_line_id.order_id.locked', '=', False))

        incoming_moves = su_env['stock.move'].search(domain, order='id desc')

        if not incoming_moves:
            return {'error': f'No hay recepciones de Órdenes de Compra abiertas para {product.display_name}'}

        seen_pickings = set()
        orders = []
        for move in incoming_moves:
            picking = move.picking_id
            if picking.id in seen_pickings:
                continue
            seen_pickings.add(picking.id)

            po = move.purchase_line_id.order_id
            if po.state != 'purchase' or getattr(po, 'locked', False):
                continue
            if getattr(po, 'receipt_status', False) == 'full':
                continue

            move_uom = (
                getattr(move, 'product_uom', False)
                or getattr(move, 'product_uom_id', False)
                or product.uom_id
            )
            rounding = move_uom.rounding if (move_uom and move_uom.rounding) else 0.01

            product_moves = picking.move_ids.filtered(
                lambda m: m.product_id.id == product.id
                and m.state not in ('done', 'cancel', 'draft')
                and m.purchase_line_id
            )
            if not product_moves:
                continue

            qty_pending = 0.0
            qty_ordered = 0.0
            qty_already_received = 0.0
            uom_name = move_uom.name if move_uom else 'Unidades'
            po_lines = product_moves.mapped('purchase_line_id')

            for pline in po_lines:
                line_moves = product_moves.filtered(lambda m: m.purchase_line_id.id == pline.id)
                moves_demand = sum(line_moves.mapped('product_uom_qty'))

                line_uom = (
                    getattr(pline, 'product_uom', False)
                    or getattr(pline, 'product_uom_id', False)
                    or move_uom
                )
                ordered_in_move_uom = self._convert_uom_qty(pline.product_qty or 0.0, line_uom, move_uom)
                received_in_move_uom = self._convert_uom_qty(pline.qty_received or 0.0, line_uom, move_uom)
                line_remaining = max(0.0, ordered_in_move_uom - received_in_move_uom)

                effective_pending = min(moves_demand, line_remaining)
                if float_compare(effective_pending, 0.0, precision_rounding=rounding) > 0:
                    qty_pending += effective_pending
                    qty_ordered += ordered_in_move_uom
                    qty_already_received += received_in_move_uom

            if float_compare(qty_pending, 0.0, precision_rounding=rounding) <= 0:
                continue

            currency = po.currency_id or po.company_id.currency_id
            currency_symbol = currency.symbol if currency else '$'
            currency_name = currency.name if currency else 'MXN'
            po_total = float(po.amount_total or 0.0)
            po_total_display = f"{currency_symbol}{po_total:,.2f} {currency_name}"

            company = po.company_id
            company_warehouses = su_env['stock.warehouse'].search_read(
                [('company_id', '=', company.id)],
                ['id', 'name', 'lot_stock_id'],
                order='name asc',
            )
            default_wh_id = picking.picking_type_id.warehouse_id.id or (
                company_warehouses[0]['id'] if company_warehouses else False
            )

            orders.append({
                'po_id': po.id,
                'po_name': po.name,
                'picking_id': picking.id,
                'picking_name': picking.name,
                'vendor_id': po.partner_id.id if po.partner_id else 0,
                'vendor_name': po.partner_id.name or 'Sin proveedor',
                'company_id': company.id,
                'company_name': company.name,
                'default_warehouse_id': default_wh_id,
                'warehouses': [{'id': w['id'], 'name': w['name']} for w in company_warehouses],
                'qty_ordered': round(qty_ordered, 2),
                'qty_received': round(qty_already_received, 2),
                'qty_pending': round(qty_pending, 2),
                'uom': uom_name,
                'po_total': round(po_total, 2),
                'currency_symbol': currency_symbol,
                'currency_name': currency_name,
                'po_total_display': po_total_display,
            })

        if not orders:
            return {'error': f'No hay saldo pendiente por recibir en Órdenes de Compra abiertas para {product.display_name}'}

        return {
            'product_id': product.id,
            'product_name': product.display_name,
            'tracking': product.tracking,
            'orders': orders,
        }

    @api.model
    def validate_truck_receipt(
        self,
        po_id,
        product_id,
        qty_received,
        lot_name,
        warehouse_id,
        picking_id=False,
        truck_plate='',
        yard_location='',
        truck_code='',
        load_capacity_m3=0.0,
        maturation_time='',
        entry_time='',
        driver_name='',
        driver_phone='',
        evidence_image=False,
        employee_id=False,
        expiration_date=False,
        client_tz='',
    ):
        try:
            qty_received = float(qty_received or 0.0)
        except (TypeError, ValueError):
            return {'error': 'Ingresa una cantidad numérica válida.'}

        lot_name = (lot_name or '').strip()
        truck_plate = (truck_plate or '').strip().upper()
        yard_location = (yard_location or '').strip().upper()
        truck_code = (truck_code or '').strip()
        if isinstance(maturation_time, (list, tuple)):
            maturation_time = (str(maturation_time[0]).strip() if maturation_time else '')
        else:
            maturation_time = (maturation_time or '').strip()
        entry_time_raw = (entry_time or '').strip()
        driver_name = (driver_name or '').strip()
        driver_phone = (driver_phone or '').strip()

        exp_date_raw = (expiration_date or '').strip() if isinstance(expiration_date, str) else False
        parsed_exp_date = False
        if exp_date_raw:
            try:
                parsed_exp_date = fields.Date.to_date(exp_date_raw)
            except Exception:
                return {'error': 'El formato de la fecha de vencimiento no es válido.'}

        if qty_received <= 0:
            return {'error': 'La cantidad recibida debe ser mayor a cero.'}
        if not lot_name:
            return {'error': 'Debes ingresar el número de lote.'}
        if not warehouse_id:
            return {'error': 'Debes seleccionar un almacén de destino.'}
        if not truck_plate:
            return {'error': 'Debes ingresar las placas del camión.'}
        if not yard_location:
            return {'error': 'Debes ingresar el patio.'}
        if not truck_code or truck_code not in TRUCK_CAPACITIES:
            return {'error': 'Debes seleccionar una Clave de camión válida.'}
        if not driver_name:
            return {'error': 'Debes ingresar el nombre del chofer.'}
        if not entry_time_raw:
            return {'error': 'Debes ingresar la hora de recepción del camión.'}
        if not evidence_image or not isinstance(evidence_image, str):
            return {'error': 'Debes tomar o adjuntar la foto de evidencia del camión.'}

        capacity_m3 = TRUCK_CAPACITIES[truck_code]
        capacity_str = format_capacity_m3(capacity_m3)
        truck_short = TRUCK_SHORT_CODES.get(truck_code, truck_code)

        clean_base64 = evidence_image.split(',')[-1].strip()
        try:
            raw_image = base64.b64decode(clean_base64, validate=True)
        except Exception:
            return {'error': 'El archivo de foto de evidencia no es válido.'}

        base_su = self.env(user=SUPERUSER_ID)
        po = base_su['purchase.order'].browse(int(po_id))
        warehouse = base_su['stock.warehouse'].browse(int(warehouse_id))
        if not po.exists() or not warehouse.exists():
            return {'error': 'Orden de Compra o Almacén no válidos.'}

        if po.state != 'purchase' or getattr(po, 'locked', False):
            return {'error': f'La Orden de Compra {po.name} ya se encuentra cerrada o bloqueada.'}
        if getattr(po, 'receipt_status', False) == 'full':
            return {'error': f'La Orden de Compra {po.name} ya fue recepcionada en su totalidad.'}

        if warehouse.company_id.id != po.company_id.id:
            return {'error': f'El almacén {warehouse.name} no pertenece a la empresa {po.company_id.name}.'}

        su_env = self.env(user=SUPERUSER_ID, context=dict(
            self.env.context,
            allowed_company_ids=[po.company_id.id],
            company_id=po.company_id.id,
            skip_backorder=True,
            skip_immediate=True,
            skip_sms=True,
        ))

        po = po.with_env(su_env)
        warehouse = warehouse.with_env(su_env)
        product = su_env['product.product'].browse(int(product_id))
        if not product.exists():
            return {'error': 'Materia prima no encontrada.'}

        picking = su_env['stock.picking']
        if picking_id:
            candidate = su_env['stock.picking'].browse(int(picking_id))
            if candidate.exists() and candidate.state in ('assigned', 'confirmed', 'waiting'):
                picking = candidate
        if not picking:
            picking = po.picking_ids.filtered(
                lambda p: p.state in ('assigned', 'confirmed', 'waiting')
                and p.picking_type_code == 'incoming'
            )[:1]
        if not picking:
            return {'error': f'No hay recepciones pendientes en inventario para {po.name}.'}

        su_env.cr.execute("SELECT id FROM stock_picking WHERE id = %s FOR UPDATE NOWAIT", [picking.id])

        target_moves = picking.move_ids.filtered(
            lambda m: m.product_id.id == product.id and m.state not in ('done', 'cancel')
        )
        if not target_moves:
            return {'error': 'El producto no tiene movimientos pendientes en esta recepción.'}

        move = target_moves[0]
        employee = su_env['hr.employee'].browse(int(employee_id)) if employee_id else su_env['hr.employee']

        local_now = self._get_local_now(po.company_id, employee, client_tz=client_tz)
        date_str = local_now.strftime('%d/%m/%Y')
        if '/' in entry_time_raw or '-' in entry_time_raw:
            formatted_entry_time = entry_time_raw
        else:
            formatted_entry_time = f"{date_str} {entry_time_raw}"
        formatted_exit_time = local_now.strftime('%d/%m/%Y %H:%M:%S')

        if (
            picking.picking_type_id.warehouse_id.id == warehouse.id
            and picking.picking_type_id.code == 'incoming'
        ):
            in_picking_type = picking.picking_type_id
        else:
            in_picking_type = warehouse.in_type_id or picking.picking_type_id

        dest_location = in_picking_type.default_location_dest_id or warehouse.lot_stock_id

        # 1. Limpiar líneas reservadas antes de cambiar almacén y ubicación
        picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')).move_line_ids.unlink()

        # 2. Actualizar cabecera, tipo de operación, ubicación y folio si cambió el almacén
        picking_vals = {
            'picking_type_id': in_picking_type.id,
            'location_dest_id': dest_location.id,
            'show_truck_info_pdf': True,
            'entry_time': formatted_entry_time,
            'exit_time': formatted_exit_time,
            'truck_plate': truck_plate,
            'yard_location': yard_location,
            'truck_code': truck_code,
            'load_capacity_m3': capacity_m3,
            'maturation_time': maturation_time or False,
            'driver_name': driver_name,
            'driver_phone': driver_phone or False,
            'expiration_date': parsed_exp_date,
            'reception_employee_id': employee.id if employee.exists() else False,
        }
        if picking.picking_type_id.id != in_picking_type.id and in_picking_type.sequence_id:
            picking_vals['name'] = in_picking_type.sequence_id.next_by_id()

        picking.write(picking_vals)

        open_moves = picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        open_moves.write({
            'picking_type_id': in_picking_type.id,
            'location_dest_id': dest_location.id,
            'warehouse_id': warehouse.id,
        })

        other_moves = open_moves - move
        if other_moves:
            other_moves.write({'picked': False})

        # 3. Buscar o crear lote y asignar fecha de vencimiento si fue proporcionada
        if product.tracking == 'none':
            product.product_tmpl_id.write({'tracking': 'lot'})

        if parsed_exp_date and 'use_expiration_date' in product.product_tmpl_id._fields:
            if not product.product_tmpl_id.use_expiration_date:
                product.product_tmpl_id.write({'use_expiration_date': True})

        exp_datetime = datetime.combine(parsed_exp_date, time(23, 59, 59)) if parsed_exp_date else False

        lot = su_env['stock.lot'].search([
            ('name', '=', lot_name),
            ('product_id', '=', product.id),
            ('company_id', 'in', [picking.company_id.id, False]),
        ], limit=1)
        if not lot:
            lot_vals = {
                'name': lot_name,
                'product_id': product.id,
                'company_id': picking.company_id.id,
            }
            if exp_datetime and 'expiration_date' in su_env['stock.lot']._fields:
                lot_vals['expiration_date'] = exp_datetime
            lot = su_env['stock.lot'].create(lot_vals)
        elif exp_datetime and 'expiration_date' in lot._fields:
            lot.write({'expiration_date': exp_datetime})

        move_uom = getattr(move, 'product_uom', False) or getattr(move, 'product_uom_id', False) or product.uom_id

        # 4. Crear la línea exacta en stock.move.line
        ml_vals = {
            'picking_id': picking.id,
            'move_id': move.id,
            'product_id': product.id,
            'product_uom_id': move_uom.id,
            'location_id': picking.location_id.id,
            'location_dest_id': dest_location.id,
            'lot_id': lot.id,
            'quantity': qty_received,
            'picked': True,
        }
        if exp_datetime and 'expiration_date' in su_env['stock.move.line']._fields:
            ml_vals['expiration_date'] = exp_datetime

        su_env['stock.move.line'].create(ml_vals)
        move.write({'picked': True})

        # 5. Validar recepción
        res_validate = picking.button_validate()
        if isinstance(res_validate, dict) and res_validate.get('res_model'):
            wiz_model = res_validate['res_model']
            wiz_ctx = dict(su_env.context, **(res_validate.get('context') or {}))
            wiz_env = su_env(context=wiz_ctx)
            wiz = wiz_env[wiz_model].browse(res_validate.get('res_id')) if res_validate.get('res_id') else wiz_env[wiz_model].create({})
            if hasattr(wiz, 'process'):
                wiz.process()
            elif hasattr(wiz, 'action_confirm'):
                wiz.action_confirm()

        if picking.state != 'done':
            return {'error': f'La recepción {picking.name} no pudo completarse automáticamente (estado actual: {picking.state}).'}

        # 6. Guardar bitácora
        log_record = su_env['truck.reception'].create({
            'name': picking.name,
            'entry_time': formatted_entry_time,
            'exit_time': formatted_exit_time,
            'purchase_id': po.id,
            'picking_id': picking.id,
            'employee_id': employee.id if employee.exists() else False,
            'product_id': product.id,
            'lot_id': lot.id,
            'expiration_date': parsed_exp_date,
            'warehouse_id': warehouse.id,
            'qty_received': qty_received,
            'uom_id': move_uom.id,
            'truck_plate': truck_plate,
            'yard_location': yard_location,
            'truck_code': truck_code,
            'load_capacity_m3': capacity_m3,
            'maturation_time': maturation_time or False,
            'driver_name': driver_name,
            'driver_phone': driver_phone or False,
            'evidence_image': clean_base64,
        })

        # 7. Forzar el volcado del tracking de campos ANTES de nuestros mensajes
        su_env.flush_all()
        su_env.cr.precommit.run()

        bot_partner = su_env.ref('base.partner_root', raise_if_not_found=False)
        author_id = bot_partner.id if bot_partner else False
        emp_label = employee.name if employee.exists() else 'Vigilancia'
        mat_html = (
            Markup("• <b>Tiempo de Maduración:</b> %s<br/>") % maturation_time
            if maturation_time else Markup("")
        )
        exp_html = (
            Markup("• <b>Fecha de Vencimiento:</b> %s<br/>") % parsed_exp_date.strftime('%d/%m/%Y')
            if parsed_exp_date else Markup("")
        )

        picking.message_post(
            body=Markup(
                "<b>Recepción en Vigilancia Validada</b><br/>"
                "• <b>Recibido por vigilancia:</b> %s<br/>"
                "• <b>Hora de Recepción:</b> %s<br/>"
                "• <b>Hora de Salida:</b> %s<br/>"
                "• <b>Placas Camión:</b> %s<br/>"
                "• <b>Patio:</b> %s<br/>"
                "• <b>Clave de Camión:</b> %s | <b>Capacidad de Carga:</b> %s m³<br/>"
                "• <b>Chofer:</b> %s<br/>"
                "%s"
                "• <b>Cantidad:</b> %s %s<br/>"
                "• <b>Lote:</b> %s<br/>"
                "%s"
                "• <b>Almacén Destino:</b> %s (%s)"
            ) % (
                emp_label,
                formatted_entry_time,
                formatted_exit_time,
                truck_plate,
                yard_location,
                truck_short,
                capacity_str,
                driver_name,
                mat_html,
                qty_received,
                move_uom.name,
                lot.name,
                exp_html,
                warehouse.name,
                dest_location.complete_name,
            ),
            author_id=author_id,
            message_type='comment',
            subtype_xmlid='mail.mt_note',
        )

        safe_picking = picking.name.replace('/', '_')
        safe_plate = ''.join(c for c in truck_plate if c.isalnum() or c in ('-', '_')) or 'CAMION'
        filename = f"evidencia_{safe_picking}_{safe_plate}.jpg"
        picking.message_post(
            body=Markup("<b>Evidencia del camión</b>"),
            attachments=[(filename, raw_image)],
            author_id=author_id,
            message_type='comment',
            subtype_xmlid='mail.mt_note',
        )

        return {
            'success': True,
            'log_id': log_record.id,
            'picking_id': picking.id,
            'picking_name': picking.name,
            'po_name': po.name,
            'product_name': product.display_name,
            'qty_received': qty_received,
            'uom_name': move_uom.name,
            'lot_name': lot.name,
            'expiration_date': parsed_exp_date.strftime('%d/%m/%Y') if parsed_exp_date else False,
            'warehouse_name': warehouse.name,
            'location_name': dest_location.complete_name,
            'truck_plate': truck_plate,
            'yard_location': yard_location,
            'truck_code_short': truck_short,
            'load_capacity_display': capacity_str,
            'maturation_time': maturation_time or False,
            'entry_time': formatted_entry_time,
            'exit_time': formatted_exit_time,
        }
