import base64
import hashlib
import hmac
import io
import urllib.parse
import uuid
from odoo import api, fields, models

try:
    import qrcode
except ImportError:
    qrcode = None


class StockLot(models.Model):
    _inherit = 'stock.lot'

    qr_access_token = fields.Char(
        string='Token Público QR',
        copy=False,
        readonly=True,
        index=True,
        default=lambda self: uuid.uuid4().hex,
    )
    qr_traceability_url = fields.Char(
        string='URL Pública de Trazabilidad',
        compute='_compute_qr_traceability_data',
    )
    qr_code_image = fields.Binary(
        string='Código QR',
        compute='_compute_qr_traceability_data',
    )
    qr_code_base64 = fields.Char(
        string='QR Base64',
        compute='_compute_qr_traceability_data',
    )

    # Campos para división en sub-lotes / entregas independientes
    qr_parent_lot_id = fields.Many2one(
        'stock.lot',
        string='Lote Padre de Origen',
        copy=False,
        readonly=True,
        index=True,
    )
    qr_child_lot_ids = fields.One2many(
        'stock.lot',
        'qr_parent_lot_id',
        string='Sub-lotes / Entregas Divididas',
    )
    qr_origin_production_id = fields.Many2one(
        'mrp.production',
        string='Orden de Fabricación Origen',
        copy=False,
        readonly=True,
    )
    qr_fixed_qty = fields.Float(
        string='Piezas Asignadas (QR)',
        copy=False,
        readonly=True,
        help='Cantidad fija asignada a este sub-lote al dividir para entrega. '
             'Permanece congelada para que su QR nunca cambie aunque el lote padre se vuelva a dividir.',
    )
    qr_partner_id = fields.Many2one(
        'res.partner',
        string='Cliente Asignado (QR)',
        copy=False,
        help='Cliente específico para esta entrega / lote. Si está vacío, se toma de la Orden de Fabricación o Entrega.',
    )

    def _ensure_qr_token(self):
        for lot in self:
            if not lot.qr_access_token:
                lot.sudo().write({'qr_access_token': uuid.uuid4().hex})

    def _compute_bulto_qr_signature(self, qty_val, bulto_idx=0, bulto_total=0):
        """Firma HMAC-SHA256 para enlaces de bulto (?qty=...&b=...&t=...&sig=...) sin dividir el lote en inventario."""
        self.ensure_one()
        self._ensure_qr_token()
        secret = self.env['ir.config_parameter'].sudo().get_param('database.secret', '') or 'mrp-qr-secret'
        qty_norm = f"{float(qty_val):.6f}"
        payload = f"{self.id}:{self.qr_access_token}:{qty_norm}:{int(bulto_idx)}:{int(bulto_total)}"
        return hmac.new(secret.encode('utf-8'), payload.encode('utf-8'), hashlib.sha256).hexdigest()[:24]

    def _verify_bulto_qr_signature(self, qty_val, bulto_idx, bulto_total, signature):
        self.ensure_one()
        if not signature or not self.qr_access_token:
            return False
        expected = self._compute_bulto_qr_signature(qty_val, bulto_idx=bulto_idx, bulto_total=bulto_total)
        return hmac.compare_digest(expected, str(signature))

    def _get_bulto_qr_url_and_b64(self, qty_val, bulto_idx=0, bulto_total=0):
        self.ensure_one()
        self._ensure_qr_token()
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '').rstrip('/')
        sig = self._compute_bulto_qr_signature(qty_val, bulto_idx=bulto_idx, bulto_total=bulto_total)
        params = {
            'qty': f"{float(qty_val):g}",
            'sig': sig,
        }
        if bulto_idx and bulto_total:
            params['b'] = int(bulto_idx)
            params['t'] = int(bulto_total)
        query_str = urllib.parse.urlencode(params)
        full_url = f"{base_url}/trazabilidad/{self.id}/{self.qr_access_token}?{query_str}"
        b64_str = self._generate_qr_base64_str(full_url)
        return full_url, b64_str

    def _generate_qr_base64_str(self, url):
        if not url:
            return False
        try:
            png_bytes = self.env['ir.actions.report'].sudo().barcode('QR', url, width=260, height=260)
            if png_bytes:
                return base64.b64encode(png_bytes).decode('ascii')
        except Exception:
            pass
        if qrcode:
            try:
                qr = qrcode.QRCode(version=1, box_size=6, border=2)
                qr.add_data(url)
                qr.make(fit=True)
                img = qr.make_image(fill_color="black", back_color="white")
                buf = io.BytesIO()
                img.save(buf, format='PNG')
                return base64.b64encode(buf.getvalue()).decode('ascii')
            except Exception:
                pass
        return False

    @api.depends('qr_access_token')
    def _compute_qr_traceability_data(self):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', '').rstrip('/')
        for lot in self:
            token = lot.qr_access_token or ''
            if token and isinstance(lot.id, int) and lot.id:
                full_url = f"{base_url}/trazabilidad/{lot.id}/{token}"
                b64_str = lot._generate_qr_base64_str(full_url)
                lot.qr_traceability_url = full_url
                lot.qr_code_base64 = b64_str
                lot.qr_code_image = b64_str.encode('ascii') if b64_str else False
            else:
                lot.qr_traceability_url = False
                lot.qr_code_base64 = False
                lot.qr_code_image = False

    def action_regenerate_qr_token(self):
        for lot in self:
            lot.qr_access_token = uuid.uuid4().hex

    def action_open_public_traceability(self):
        self.ensure_one()
        self._ensure_qr_token()
        return {
            'type': 'ir.actions.act_url',
            'url': self.qr_traceability_url,
            'target': 'new',
        }

    def action_print_single_lot_qr(self):
        self.ensure_one()
        self._ensure_qr_token()
        return self.env.ref(
            'mrp_qr_public_traceability.action_report_lot_qr_traceability'
        ).report_action(self)

    def _get_main_customer_partner(self, partner):
        """Devuelve siempre el cliente comercial / empresa matriz (nunca una dirección de entrega o factura hija)."""
        if not partner:
            return self.env['res.partner']
        p = partner.sudo()
        if p.commercial_partner_id:
            p = p.commercial_partner_id
        visited = set()
        while p.parent_id and not p.is_company and p.id not in visited:
            visited.add(p.id)
            p = p.parent_id
        return p

    def _get_picking_main_customer(self, picking):
        if not picking:
            return self.env['res.partner']
        pk = picking.sudo()
        if 'sale_id' in pk._fields and pk.sale_id and pk.sale_id.partner_id:
            return self._get_main_customer_partner(pk.sale_id.partner_id)
        if pk.partner_id:
            return self._get_main_customer_partner(pk.partner_id)
        return self.env['res.partner']

    def action_open_qr_label_wizard(self):
        """Abre el asistente para imprimir el QR directo o dividir el lote en entregas."""
        self.ensure_one()
        self._ensure_qr_token()
        productions, _ = self._find_traceability_productions()
        mo = productions[0] if productions else self.env['mrp.production']
        raw_partner = self.qr_partner_id or (mo._get_traceability_customer_record(lot=self) if mo else self.env['res.partner'])
        partner = self._get_main_customer_partner(raw_partner)
        return {
            'name': 'Impresión de Etiquetas QR de Trazabilidad',
            'type': 'ir.actions.act_window',
            'res_model': 'mrp.qr.label.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                **self.env.context,
                'allowed_company_ids': list(set(
                    self.env.companies.ids
                    + ([mo.company_id.id] if mo and mo.company_id else [])
                    + ([self.company_id.id] if self.company_id else [])
                )),
                'default_production_id': mo.id if mo else False,
                'default_lot_id': self.id,
                'default_default_partner_id': partner.id if partner else False,
            },
        }

    def _format_dt(self, dt_val):
        if not dt_val:
            return ''
        try:
            local_dt = fields.Datetime.context_timestamp(self, dt_val)
            return local_dt.strftime('%d/%m/%Y %H:%M')
        except Exception:
            return str(dt_val)

    def _format_qty(self, qty_val):
        if qty_val is False or qty_val is None:
            return '0'
        if float(qty_val).is_integer():
            return f"{int(qty_val):,}"
        return f"{qty_val:,.2f}"

    def _get_uom_name(self, record):
        uom = getattr(record, 'product_uom_id', False) or getattr(record, 'uom_id', False)
        return uom.name if uom else ''

    def _clean_product_name(self, product):
        """Devuelve el nombre del producto sin el prefijo [REFERENCIA_INTERNA]."""
        if not product:
            return ''
        return product.name or product.display_name or ''

    def _find_lot_direct_productions(self, lot_sudo):
        """Busca las OFs asociadas directamente a un lote específico."""
        finished_move_lines = self.env['stock.move.line'].sudo().search([
            ('lot_id', '=', lot_sudo.id),
            ('state', '=', 'done'),
            ('move_id.production_id', '!=', False),
        ], order='date desc, id desc')

        productions = finished_move_lines.mapped('move_id.production_id')

        if not productions and lot_sudo.qr_origin_production_id:
            productions = lot_sudo.qr_origin_production_id.sudo()

        MoModel = self.env['mrp.production'].sudo()
        if not productions and 'lot_producing_ids' in MoModel._fields:
            productions = MoModel.search([
                ('lot_producing_ids', 'in', [lot_sudo.id]),
                ('state', 'in', ['done', 'progress', 'to_close']),
            ], order='id desc')
        if not productions and 'lot_producing_id' in MoModel._fields:
            productions = MoModel.search([
                ('lot_producing_id', '=', lot_sudo.id),
                ('state', 'in', ['done', 'progress', 'to_close']),
            ], order='id desc')

        return productions, finished_move_lines

    def _find_traceability_productions(self):
        """Encuentra las OFs del lote actual o recorre la jerarquía hacia el lote padre raíz."""
        self.ensure_one()
        current = self.sudo()
        visited = set()
        while current and current.id not in visited:
            visited.add(current.id)
            productions, finished_lines = self._find_lot_direct_productions(current)
            if productions:
                return productions, finished_lines
            current = current.qr_parent_lot_id
        return self.env['mrp.production'].sudo(), self.env['stock.move.line'].sudo()

    def _get_base_lot_initial_qty(self):
        """Calcula la cantidad base inicial del lote (antes de restar sub-lotes hijos)."""
        self.ensure_one()
        LotSudo = self.sudo()
        if LotSudo.qr_fixed_qty > 0:
            return LotSudo.qr_fixed_qty

        productions, finished_lines = self._find_lot_direct_productions(LotSudo)
        if finished_lines:
            return sum(
                (ml.quantity if 'quantity' in ml._fields else getattr(ml, 'qty_done', 0.0))
                for ml in finished_lines
            )
        if productions:
            return sum((getattr(mo, 'qty_producing', 0.0) or mo.product_qty) for mo in productions)
        if hasattr(LotSudo, 'product_qty') and LotSudo.product_qty > 0:
            return LotSudo.product_qty
        return 0.0

    def _get_available_qty_to_split(self):
        """Devuelve cuántas piezas quedan disponibles en este lote para seguir dividiendo en nuevas entregas."""
        self.ensure_one()
        LotSudo = self.sudo()
        quants = self.env['stock.quant'].sudo().search([
            ('product_id', '=', LotSudo.product_id.id),
            ('lot_id', '=', LotSudo.id),
            ('location_id.usage', '=', 'internal'),
            ('quantity', '>', 0),
        ])
        stock_on_hand = sum(quants.mapped('quantity'))
        if stock_on_hand > 0:
            return stock_on_hand

        # Respaldo documental si el lote aún está en proceso o ya salió de almacén pero no se ha dividido todo
        base_qty = LotSudo._get_base_lot_initial_qty()
        already_split = sum(LotSudo.qr_child_lot_ids.mapped('qr_fixed_qty'))
        return max(0.0, base_qty - already_split)

    def _get_traceability_company(self, productions=None):
        """Obtiene siempre primero la empresa de la Orden de Fabricación (ej. Hydroponic),
        sin importar qué empresa tenga activa el usuario en su sesión principal."""
        self.ensure_one()
        LotSudo = self.sudo()
        if productions is None:
            productions, _ = LotSudo._find_traceability_productions()
        if productions:
            mo_with_company = productions.filtered(lambda m: m.company_id)
            if mo_with_company:
                return mo_with_company[0].company_id
        if LotSudo.qr_origin_production_id and LotSudo.qr_origin_production_id.company_id:
            return LotSudo.qr_origin_production_id.company_id
        if LotSudo.qr_parent_lot_id and LotSudo.qr_parent_lot_id.company_id:
            return LotSudo.qr_parent_lot_id.company_id
        if LotSudo.company_id:
            return LotSudo.company_id
        return self.env.company

    def _get_public_traceability_data(self, override_qty=None, bulto_label=''):
        """Consolida Empresa, Cliente, Piezas Producidas, Fecha de Registro, OF, OTs + Empleados y Lotes de insumos."""
        self.ensure_one()
        LotSudo = self.sudo()

        productions, root_finished_lines = LotSudo._find_traceability_productions()

        total_produced_qty = 0.0
        produced_uom_name = self._get_uom_name(LotSudo.product_id)
        customer_partner = self._get_main_customer_partner(LotSudo.qr_partner_id) if LotSudo.qr_partner_id else self.env['res.partner']

        if not customer_partner and LotSudo.qr_parent_lot_id and LotSudo.qr_parent_lot_id.qr_partner_id:
            customer_partner = self._get_main_customer_partner(LotSudo.qr_parent_lot_id.qr_partner_id)

        mo_data_list = []
        for mo in productions:
            if not customer_partner:
                customer_partner = mo._get_traceability_customer_record(lot=LotSudo)

            mo_lot_lines = root_finished_lines.filtered(lambda ml: ml.move_id.production_id.id == mo.id)
            if mo_lot_lines:
                mo_qty = sum(
                    (ml.quantity if 'quantity' in ml._fields else getattr(ml, 'qty_done', 0.0))
                    for ml in mo_lot_lines
                )
                uom_name = self._get_uom_name(mo_lot_lines[0]) or self._get_uom_name(mo)
            else:
                mo_qty = getattr(mo, 'qty_producing', 0.0) or mo.product_qty
                uom_name = self._get_uom_name(mo)

            total_produced_qty += mo_qty
            if uom_name:
                produced_uom_name = uom_name

            workorders_info = []
            for wo in mo.workorder_ids:
                workorders_info.append({
                    'name': wo.name,
                    'workcenter': wo.workcenter_id.name or '-',
                    'state': dict(wo._fields['state'].selection).get(wo.state, wo.state),
                    'employee': wo._get_traceability_employee_names(),
                    'date_finished': self._format_dt(getattr(wo, 'date_finished', False)),
                })

            components_info = []
            seen_comp_lots = set()
            active_raw_moves = mo.move_raw_ids.filtered(lambda m: m.state != 'cancel')
            for raw_move in active_raw_moves:
                move_has_detail = False
                valid_mls = raw_move.move_line_ids.filtered(
                    lambda ml: ml.state == 'done' or getattr(ml, 'quantity', 0.0) > 0
                )
                for ml in valid_mls:
                    qty_val = ml.quantity if 'quantity' in ml._fields else getattr(ml, 'qty_done', 0.0)
                    if qty_val <= 0:
                        continue
                    move_has_detail = True
                    prod_clean_name = self._clean_product_name(ml.product_id)
                    lot_label = ml.lot_id.name if ml.lot_id else 'Sin lote / Granel'
                    dedup_key = (ml.product_id.id, lot_label)
                    if dedup_key in seen_comp_lots:
                        continue
                    seen_comp_lots.add(dedup_key)
                    components_info.append({
                        'product_name': prod_clean_name,
                        'lot_name': lot_label,
                    })
                if not move_has_detail:
                    move_qty = getattr(raw_move, 'quantity', 0.0)
                    if move_qty <= 0 and raw_move.state == 'done':
                        move_qty = raw_move.product_uom_qty
                    if move_qty > 0:
                        prod_clean_name = self._clean_product_name(raw_move.product_id)
                        lot_label = 'Sin lote / Granel'
                        dedup_key = (raw_move.product_id.id, lot_label)
                        if dedup_key not in seen_comp_lots:
                            seen_comp_lots.add(dedup_key)
                            components_info.append({
                                'product_name': prod_clean_name,
                                'lot_name': lot_label,
                            })

            date_done = getattr(mo, 'date_finished', False) or getattr(mo, 'date_start', False)
            quality_params = mo._get_traceability_quality_params()
            mo_data_list.append({
                'id': mo.id,
                'name': mo.name,
                'date_finished': self._format_dt(date_done),
                'responsible': mo.user_id.name if mo.user_id else '-',
                'uom': uom_name,
                'workorders': workorders_info,
                'quality_params': quality_params,
                'components': components_info,
            })

        # Cantidad mostrada en el certificado QR:
        # 1) Si es un sub-lote con cantidad fija asignada (qr_fixed_qty > 0):
        #    - Si no se volvió a subdividir, muestra su qr_fixed_qty inmutable (nunca cambia aunque el padre se divida N veces).
        #    - Si este sub-lote a su vez se subdividió, descuenta únicamente sus propios hijos directos.
        # 2) Si es el lote padre original: muestra su cantidad producida menos lo repartido a sub-lotes (si queda saldo > 0).
        if override_qty is not None and float(override_qty) > 0:
            display_qty = float(override_qty)
        else:
            children_allocated = sum(LotSudo.qr_child_lot_ids.mapped('qr_fixed_qty'))
            if LotSudo.qr_fixed_qty > 0:
                if children_allocated > 0 and children_allocated < LotSudo.qr_fixed_qty:
                    display_qty = LotSudo.qr_fixed_qty - children_allocated
                else:
                    display_qty = LotSudo.qr_fixed_qty
            else:
                if total_produced_qty <= 0 and hasattr(LotSudo, 'product_qty') and LotSudo.product_qty > 0:
                    total_produced_qty = LotSudo.product_qty
                if children_allocated > 0 and children_allocated < total_produced_qty:
                    display_qty = total_produced_qty - children_allocated
                else:
                    display_qty = total_produced_qty

        # Respaldo directo por entrega de salida si no hubo OF o la OF no tenía cliente
        if not customer_partner:
            out_lines = self.env['stock.move.line'].sudo().search([
                ('lot_id', '=', LotSudo.id),
                ('picking_id.picking_type_code', '=', 'outgoing'),
                ('picking_id.partner_id', '!=', False),
                ('state', '!=', 'cancel'),
            ], order='id desc', limit=1)
            if out_lines and out_lines.picking_id:
                customer_partner = self._get_picking_main_customer(out_lines.picking_id)

        customer_name = (customer_partner.name or customer_partner.display_name or '') if customer_partner else ''

        return {
            'lot_name': LotSudo.name,
            'bulto_label': bulto_label or '',
            'product_name': self._clean_product_name(LotSudo.product_id),
            'company': LotSudo._get_traceability_company(productions=productions),
            'customer_name': customer_name or 'No especificado',
            'produced_qty_str': self._format_qty(display_qty),
            'produced_uom': produced_uom_name,
            'create_date': self._format_dt(LotSudo.create_date),
            'productions': mo_data_list,
        }
