import base64
import logging
from markupsafe import Markup
from odoo import SUPERUSER_ID, api, fields, models

_logger = logging.getLogger(__name__)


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
    warehouse_id = fields.Many2one('stock.warehouse', string='Almacén', readonly=True)
    qty_received = fields.Float(string='Cantidad Recibida', readonly=True)
    uom_id = fields.Many2one('uom.uom', string='Unidad de Medida', readonly=True)
    truck_plate = fields.Char(string='Placas del Camión', readonly=True)
    trailer_box = fields.Char(string='Caja', readonly=True)
    driver_name = fields.Char(string='Chofer', readonly=True)
    driver_phone = fields.Char(string='Celular', readonly=True)
    seal_number = fields.Char(string='Sello', readonly=True)
    carrier_line = fields.Char(string='Línea', readonly=True)
    evidence_image = fields.Image(string='Foto de Evidencia', max_width=1280, max_height=1280)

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
    def get_po_by_product_barcode(self, barcode):
        barcode = (barcode or '').strip()
        if not barcode:
            return {'error': 'El código de barras está vacío.'}

        su_env = self.env(user=SUPERUSER_ID)
        product = self._find_product_by_barcode(barcode)
        if not product:
            return {'error': f'No existe ningún producto con el código de barras: {barcode}'}

        incoming_moves = su_env['stock.move'].search([
            ('product_id', '=', product.id),
            ('state', 'in', ('assigned', 'confirmed', 'waiting', 'partially_available')),
            ('picking_id.picking_type_code', '=', 'incoming'),
            ('picking_id.state', 'in', ('assigned', 'confirmed', 'waiting')),
            ('purchase_line_id.order_id.state', '=', 'purchase'),
        ])

        if not incoming_moves:
            return {'error': f'No hay recepciones de Órdenes de Compra pendientes para {product.display_name}'}

        seen_pickings = set()
        orders = []
        for move in incoming_moves:
            picking = move.picking_id
            if picking.id in seen_pickings:
                continue
            seen_pickings.add(picking.id)

            po = move.purchase_line_id.order_id
            company = po.company_id
            company_warehouses = su_env['stock.warehouse'].search_read(
                [('company_id', '=', company.id)],
                ['id', 'name', 'lot_stock_id'],
                order='name asc',
            )
            default_wh_id = picking.picking_type_id.warehouse_id.id or (
                company_warehouses[0]['id'] if company_warehouses else False
            )

            product_moves = picking.move_ids.filtered(
                lambda m: m.product_id.id == product.id and m.state not in ('done', 'cancel')
            )
            qty_pending = sum(product_moves.mapped('product_uom_qty'))
            move_uom = (
                getattr(move, 'product_uom', False)
                or getattr(move, 'product_uom_id', False)
                or product.uom_id
            )

            orders.append({
                'po_id': po.id,
                'po_name': po.name,
                'picking_id': picking.id,
                'picking_name': picking.name,
                'vendor_name': po.partner_id.name or 'Sin proveedor',
                'company_id': company.id,
                'company_name': company.name,
                'default_warehouse_id': default_wh_id,
                'warehouses': [{'id': w['id'], 'name': w['name']} for w in company_warehouses],
                'qty_ordered': move.purchase_line_id.product_qty,
                'qty_pending': round(qty_pending, 2),
                'uom': move_uom.name if move_uom else 'Unidades',
            })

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
        trailer_box='',
        driver_name='',
        driver_phone='',
        seal_number='',
        carrier_line='',
        evidence_image=False,
        employee_id=False,
    ):
        try:
            qty_received = float(qty_received or 0.0)
        except (TypeError, ValueError):
            return {'error': 'Ingresa una cantidad numérica válida.'}

        lot_name = (lot_name or '').strip()
        truck_plate = (truck_plate or '').strip().upper()
        trailer_box = (trailer_box or '').strip().upper()
        driver_name = (driver_name or '').strip()
        driver_phone = (driver_phone or '').strip()
        seal_number = (seal_number or '').strip().upper()
        carrier_line = (carrier_line or '').strip().upper()

        if qty_received <= 0:
            return {'error': 'La cantidad recibida debe ser mayor a cero.'}
        if not lot_name:
            return {'error': 'Debes ingresar el número de lote.'}
        if not warehouse_id:
            return {'error': 'Debes seleccionar un almacén de destino.'}
        if not truck_plate:
            return {'error': 'Debes ingresar las placas del camión.'}
        if not trailer_box:
            return {'error': 'Debes ingresar la caja.'}
        if not driver_name:
            return {'error': 'Debes ingresar el nombre del chofer.'}
        if not driver_phone:
            return {'error': 'Debes ingresar el celular del chofer.'}
        if not seal_number:
            return {'error': 'Debes ingresar el número de sello.'}
        if not carrier_line:
            return {'error': 'Debes ingresar la línea transportista.'}
        if not evidence_image or not isinstance(evidence_image, str):
            return {'error': 'Debes tomar o adjuntar la foto de evidencia del camión.'}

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

        dest_location = warehouse.lot_stock_id
        in_picking_type = warehouse.in_type_id or picking.picking_type_id

        # 1. Limpiar líneas reservadas antes de cambiar almacén y ubicación
        picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')).move_line_ids.unlink()

        # 2. Actualizar cabecera, tipo de operación, ubicación y folio si cambió el almacén
        picking_vals = {
            'picking_type_id': in_picking_type.id,
            'location_dest_id': dest_location.id,
            'truck_plate': truck_plate,
            'trailer_box': trailer_box,
            'driver_name': driver_name,
            'driver_phone': driver_phone,
            'seal_number': seal_number,
            'carrier_line': carrier_line,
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

        # 3. Buscar o crear lote
        if product.tracking == 'none':
            product.product_tmpl_id.write({'tracking': 'lot'})

        lot = su_env['stock.lot'].search([
            ('name', '=', lot_name),
            ('product_id', '=', product.id),
            ('company_id', 'in', [picking.company_id.id, False]),
        ], limit=1)
        if not lot:
            lot = su_env['stock.lot'].create({
                'name': lot_name,
                'product_id': product.id,
                'company_id': picking.company_id.id,
            })

        move_uom = getattr(move, 'product_uom', False) or getattr(move, 'product_uom_id', False) or product.uom_id

        # 4. Crear la línea exacta en stock.move.line
        su_env['stock.move.line'].create({
            'picking_id': picking.id,
            'move_id': move.id,
            'product_id': product.id,
            'product_uom_id': move_uom.id,
            'location_id': picking.location_id.id,
            'location_dest_id': dest_location.id,
            'lot_id': lot.id,
            'quantity': qty_received,
            'picked': True,
        })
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
            'purchase_id': po.id,
            'picking_id': picking.id,
            'employee_id': employee.id if employee.exists() else False,
            'product_id': product.id,
            'lot_id': lot.id,
            'warehouse_id': warehouse.id,
            'qty_received': qty_received,
            'uom_id': move_uom.id,
            'truck_plate': truck_plate,
            'trailer_box': trailer_box,
            'driver_name': driver_name,
            'driver_phone': driver_phone,
            'seal_number': seal_number,
            'carrier_line': carrier_line,
            'evidence_image': clean_base64,
        })

        # 7. Forzar el volcado del tracking de campos ANTES de nuestros mensajes
        # Así los cambios automáticos quedan hasta abajo y los datos + foto arriba
        su_env.flush_all()
        su_env.cr.precommit.run()

        bot_partner = su_env.ref('base.partner_root', raise_if_not_found=False)
        author_id = bot_partner.id if bot_partner else False
        emp_label = employee.name if employee.exists() else 'Vigilancia'

        picking.message_post(
            body=Markup(
                "<b>Recepción en Andén Validada</b><br/>"
                "• <b>Recibido por vigilancia:</b> %s<br/>"
                "• <b>Placas Camión:</b> %s<br/>"
                "• <b>Caja:</b> %s<br/>"
                "• <b>Línea:</b> %s<br/>"
                "• <b>Chofer:</b> %s (%s)<br/>"
                "• <b>Sello:</b> %s<br/>"
                "• <b>Cantidad:</b> %s %s<br/>"
                "• <b>Lote:</b> %s<br/>"
                "• <b>Almacén Destino:</b> %s (%s)"
            ) % (
                emp_label,
                truck_plate,
                trailer_box,
                carrier_line,
                driver_name,
                driver_phone,
                seal_number,
                qty_received,
                move_uom.name,
                lot.name,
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
            'picking_name': picking.name,
            'qty_received': qty_received,
            'lot_name': lot.name,
            'warehouse_name': warehouse.name,
            'location_name': dest_location.complete_name,
            'truck_plate': truck_plate,
        }
