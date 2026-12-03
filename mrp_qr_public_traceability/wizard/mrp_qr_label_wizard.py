import uuid
from odoo import api, fields, models
from odoo.exceptions import UserError


class MrpQrLabelWizard(models.TransientModel):
    _name = 'mrp.qr.label.wizard'
    _description = 'Asistente de Impresión y División de Lotes QR'

    production_id = fields.Many2one(
        'mrp.production',
        string='Orden de Fabricación',
        readonly=True,
    )
    allowed_lot_ids = fields.Many2many(
        'stock.lot',
        compute='_compute_allowed_lot_ids',
    )
    lot_id = fields.Many2one(
        'stock.lot',
        string='Lote Origen',
        required=True,
        domain="[('id', 'in', allowed_lot_ids)]",
    )
    product_id = fields.Many2one(
        'product.product',
        related='lot_id.product_id',
        string='Producto',
        readonly=True,
    )
    default_partner_id = fields.Many2one(
        'res.partner',
        string='Cliente por Defecto',
    )
    available_qty = fields.Float(
        string='Disponible para Dividir / Entregar',
        compute='_compute_lot_stats',
    )
    total_split_qty = fields.Float(
        string='Total a Dividir en esta Operación',
        compute='_compute_total_split_qty',
    )
    remaining_after_split_qty = fields.Float(
        string='Saldo Restante en Lote Origen',
        compute='_compute_total_split_qty',
    )
    has_existing_sublots = fields.Boolean(
        compute='_compute_lot_stats',
    )
    next_remainder_lot_name = fields.Char(
        string='Siguiente Folio para Saldo Restante',
        compute='_compute_lot_stats',
    )
    mode = fields.Selection(
        selection=[
            ('direct', 'Imprimir etiqueta QR sin dividir (lote completo o saldo restante)'),
            ('split', 'Dividir en entregas (crear sub-lotes con QR independiente)'),
            ('reprint', 'Reimprimir QR de sub-lotes ya creados anteriormente'),
        ],
        string='Acción a realizar',
        default='direct',
        required=True,
    )
    batch_sublot_count = fields.Integer(
        string='Cantidad de Sub-lotes',
        default=0,
        help='Cantidad de sub-lotes iguales que deseas generar de una sola vez (ej. 10).',
    )
    batch_sublot_qty = fields.Float(
        string='Piezas por Sub-lote',
        default=0.0,
        help='Cantidad de piezas que tendrá cada sub-lote generado (ej. 150).',
    )
    line_ids = fields.One2many(
        'mrp.qr.label.wizard.line',
        'wizard_id',
        string='Entregas / Sub-lotes a Generar',
    )
    reprint_lot_ids = fields.Many2many(
        'stock.lot',
        'mrp_qr_wizard_reprint_lot_rel',
        'wizard_id',
        'lot_id',
        string='Sub-lotes Existentes para Reimprimir',
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        lot_id = res.get('lot_id') or self.env.context.get('default_lot_id')
        if lot_id:
            lot = self.env['stock.lot'].sudo().browse(lot_id).exists()
            if lot and lot.qr_child_lot_ids and lot._get_available_qty_to_split() <= 1e-6:
                res['mode'] = 'reprint'
                res['reprint_lot_ids'] = [(6, 0, lot.qr_child_lot_ids.ids)]
        return res

    @api.depends('production_id', 'lot_id')
    def _compute_allowed_lot_ids(self):
        for wiz in self:
            if wiz.production_id:
                base_lots = wiz.production_id._get_produced_lots()
                child_lots = base_lots.mapped('qr_child_lot_ids')
                wiz.allowed_lot_ids = base_lots | child_lots
            elif wiz.lot_id:
                wiz.allowed_lot_ids = wiz.lot_id | wiz.lot_id.qr_child_lot_ids
            else:
                wiz.allowed_lot_ids = self.env['stock.lot'].search([], limit=100)

    @api.depends('lot_id')
    def _compute_lot_stats(self):
        for wiz in self:
            if wiz.lot_id:
                avail = wiz.lot_id._get_available_qty_to_split()
                has_subs = bool(wiz.lot_id.qr_child_lot_ids)
                wiz.available_qty = avail
                wiz.has_existing_sublots = has_subs
                if has_subs and avail > 1e-6:
                    next_seq = len(wiz.lot_id.qr_child_lot_ids) + 1
                    wiz.next_remainder_lot_name = wiz._next_suggested_sublot_name(wiz.lot_id, next_seq)
                else:
                    wiz.next_remainder_lot_name = False
            else:
                wiz.available_qty = 0.0
                wiz.has_existing_sublots = False
                wiz.next_remainder_lot_name = False

    @api.depends('line_ids.quantity', 'available_qty')
    def _compute_total_split_qty(self):
        for wiz in self:
            total = sum(wiz.line_ids.mapped('quantity'))
            wiz.total_split_qty = total
            wiz.remaining_after_split_qty = wiz.available_qty - total

    def _next_suggested_sublot_name(self, base_lot, seq_number, exclude_names=None):
        """Genera un nombre consecutivo único basado en el lote origen (ej. LOTE001-01, LOTE001-02, LOTE001-03)."""
        LotModel = self.env['stock.lot'].sudo()
        excluded = set(exclude_names or [])
        idx = max(1, seq_number)
        while True:
            candidate = f"{base_lot.name}-{idx:02d}"
            if candidate not in excluded:
                exists = LotModel.search_count([
                    ('name', '=', candidate),
                    ('product_id', '=', base_lot.product_id.id),
                ])
                if not exists:
                    return candidate
            idx += 1

    @api.onchange('mode', 'lot_id')
    def _onchange_mode_or_lot(self):
        if not self.lot_id:
            return
        if self.mode == 'reprint':
            self.reprint_lot_ids = self.lot_id.qr_child_lot_ids
        elif self.mode == 'split' and not self.line_ids:
            existing_count = len(self.lot_id.qr_child_lot_ids)
            name_1 = self._next_suggested_sublot_name(self.lot_id, existing_count + 1)
            name_2 = self._next_suggested_sublot_name(
                self.lot_id,
                existing_count + 2,
                exclude_names={name_1},
            )
            self.line_ids = [
                (0, 0, {
                    'lot_name': name_1,
                    'quantity': 0.0,
                    'partner_id': self.default_partner_id.id if self.default_partner_id else False,
                }),
                (0, 0, {
                    'lot_name': name_2,
                    'quantity': 0.0,
                    'partner_id': self.default_partner_id.id if self.default_partner_id else False,
                }),
            ]

    def _populate_batch_lines(self):
        """Genera automáticamente N líneas consecutivas con la cantidad de piezas indicada."""
        self.ensure_one()
        if not self.lot_id:
            raise UserError('Selecciona primero un Lote Origen.')
        if self.batch_sublot_count <= 0:
            raise UserError('Ingresa una Cantidad de Sub-lotes mayor a 0 (por ejemplo, 5 o 10).')
        if self.batch_sublot_qty <= 0:
            raise UserError('Ingresa una cantidad de Piezas por Sub-lote mayor a 0.')

        available = self.lot_id._get_available_qty_to_split()
        total_batch = self.batch_sublot_count * self.batch_sublot_qty
        if total_batch - available > 1e-5:
            raise UserError(
                f"El total solicitado ({self.batch_sublot_count} sub-lotes × {self.batch_sublot_qty:,.2f} = "
                f"{total_batch:,.2f} piezas) supera el saldo disponible en el lote {self.lot_id.name} ({available:,.2f} piezas)."
            )

        existing_lots = self.env['stock.lot'].sudo().search([
            ('product_id', '=', self.lot_id.product_id.id),
            ('name', '=like', f"{self.lot_id.name}-%"),
        ])
        taken_names = set(existing_lots.mapped('name'))

        idx = len(self.lot_id.qr_child_lot_ids) + 1
        partner_id = self.default_partner_id.id if self.default_partner_id else False
        commands = [(5, 0, 0)]

        for _ in range(self.batch_sublot_count):
            while True:
                candidate = f"{self.lot_id.name}-{idx:02d}"
                idx += 1
                if candidate not in taken_names:
                    taken_names.add(candidate)
                    break
            commands.append((0, 0, {
                'lot_name': candidate,
                'quantity': self.batch_sublot_qty,
                'partner_id': partner_id,
            }))

        self.write({'line_ids': commands})

    def action_generate_batch_lines(self):
        """Botón para llenar la tabla de sub-lotes de forma masiva manteniendo abierta la ventana."""
        self.ensure_one()
        self._populate_batch_lines()
        return {
            'name': 'Etiqueta QR y División por Entregas',
            'type': 'ir.actions.act_window',
            'res_model': 'mrp.qr.label.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'context': dict(self.env.context),
        }

    def _move_stock_to_sublot(self, source_lot, sub_lot, qty_to_move):
        """Transfiere la existencia física en almacén (stock.quant) del lote origen al nuevo sub-lote."""
        Quant = self.env['stock.quant'].sudo()
        product = source_lot.product_id
        quants = Quant.search([
            ('product_id', '=', product.id),
            ('lot_id', '=', source_lot.id),
            ('location_id.usage', '=', 'internal'),
            ('quantity', '>', 0),
        ], order='quantity desc, id asc')

        remaining = qty_to_move
        for src_quant in quants:
            if remaining <= 1e-6:
                break
            take_qty = min(remaining, src_quant.quantity)
            if take_qty <= 0:
                continue

            loc = src_quant.location_id
            company = src_quant.company_id or sub_lot.company_id or source_lot.company_id or self.env.company
            reason = f"División QR {source_lot.name} -> {sub_lot.name}"
            allowed_cids = list(set(self.env.companies.ids + [company.id]))
            QuantCtx = Quant.with_company(company).with_context(allowed_company_ids=allowed_cids, inventory_name=reason)

            applied = False
            try:
                with self.env.cr.savepoint():
                    src_quant_ctx = src_quant.with_company(company).with_context(allowed_company_ids=allowed_cids, inventory_name=reason)
                    src_quant_ctx.write({'inventory_quantity': src_quant.quantity - take_qty})
                    src_quant_ctx.action_apply_inventory()

                    dest_quant = QuantCtx.search([
                        ('product_id', '=', product.id),
                        ('location_id', '=', loc.id),
                        ('lot_id', '=', sub_lot.id),
                        ('company_id', '=', company.id),
                    ], limit=1)
                    if not dest_quant:
                        dest_quant = QuantCtx.create({
                            'product_id': product.id,
                            'location_id': loc.id,
                            'lot_id': sub_lot.id,
                            'company_id': company.id,
                            'inventory_quantity': take_qty,
                        })
                    else:
                        dest_quant.write({'inventory_quantity': dest_quant.quantity + take_qty})
                    dest_quant.action_apply_inventory()
                    applied = True
            except Exception:
                applied = False

            if not applied:
                Quant._update_available_quantity(product, loc, -take_qty, lot_id=source_lot)
                Quant._update_available_quantity(product, loc, take_qty, lot_id=sub_lot)

            remaining -= take_qty

    def _create_sublot_for_delivery(self, source_lot, origin_mo, sub_name, qty, partner):
        """Crea un sub-lote independiente con cantidad congelada, token único y transfiere sus existencias."""
        LotModel = self.env['stock.lot'].sudo()
        company_id = (
            (origin_mo.company_id.id if origin_mo and origin_mo.company_id else False)
            or source_lot.sudo().company_id.id
            or self.env.company.id
        )
        sub_lot = LotModel.create({
            'name': sub_name,
            'product_id': source_lot.product_id.id,
            'company_id': company_id,
            'qr_access_token': uuid.uuid4().hex,
            'qr_parent_lot_id': source_lot.id,
            'qr_origin_production_id': origin_mo.id if origin_mo else False,
            'qr_fixed_qty': qty,
            'qr_partner_id': partner.id if partner else False,
        })
        self._move_stock_to_sublot(source_lot, sub_lot, qty)
        return sub_lot

    def action_confirm_and_print(self):
        self.ensure_one()
        ReportAction = self.env.ref('mrp_qr_public_traceability.action_report_lot_qr_traceability')

        productions, _ = self.lot_id._find_traceability_productions()
        origin_mo = self.production_id or (productions[0] if productions else self.env['mrp.production'])

        # MODO 1: Impresión sin dividir (lote completo si nunca se ha dividido, o nuevo sub-lote consecutivo si ya tuvo entregas previas)
        if self.mode == 'direct':
            if self.lot_id.qr_child_lot_ids:
                available = self.lot_id._get_available_qty_to_split()
                if available <= 1e-6:
                    raise UserError(
                        f"El lote {self.lot_id.name} ya fue repartido por completo en entregas previas (0 piezas disponibles). "
                        f"Selecciona 'Reimprimir QR de sub-lotes ya creados anteriormente' para volver a descargar sus etiquetas."
                    )
                next_seq = len(self.lot_id.qr_child_lot_ids) + 1
                sub_name = self._next_suggested_sublot_name(self.lot_id, next_seq)
                partner = self.lot_id._get_main_customer_partner(self.default_partner_id or self.lot_id.qr_partner_id)
                remainder_sublot = self._create_sublot_for_delivery(
                    source_lot=self.lot_id,
                    origin_mo=origin_mo,
                    sub_name=sub_name,
                    qty=available,
                    partner=partner,
                )
                return ReportAction.report_action(remainder_sublot)

            self.lot_id._ensure_qr_token()
            if self.default_partner_id and not self.lot_id.qr_partner_id and self.lot_id.qr_parent_lot_id:
                main_partner = self.lot_id._get_main_customer_partner(self.default_partner_id)
                self.lot_id.sudo().write({'qr_partner_id': main_partner.id})
            return ReportAction.report_action(self.lot_id)

        # MODO 2: Reimprimir sub-lotes existentes sin modificar ni volver a dividir
        if self.mode == 'reprint':
            if not self.reprint_lot_ids:
                raise UserError('Selecciona al menos un sub-lote existente para reimprimir su etiqueta QR.')
            self.reprint_lot_ids._ensure_qr_token()
            return ReportAction.report_action(self.reprint_lot_ids)

        # MODO 3: Dividir en entregas (crear sub-lotes independientes)
        valid_lines = self.line_ids.filtered(lambda l: l.quantity > 0)
        if not valid_lines and self.batch_sublot_count > 0 and self.batch_sublot_qty > 0:
            self._populate_batch_lines()
            valid_lines = self.line_ids.filtered(lambda l: l.quantity > 0)

        if not valid_lines:
            raise UserError(
                'Ingresa al menos una línea con cantidad mayor a 0, o usa la opción de Generación Rápida '
                '(Cantidad de Sub-lotes y Piezas por Sub-lote) para dividir el lote.'
            )

        available = self.lot_id._get_available_qty_to_split()
        total_requested = sum(valid_lines.mapped('quantity'))
        if total_requested - available > 1e-5:
            raise UserError(
                f"La suma de piezas a dividir ({total_requested:,.2f}) supera el saldo disponible "
                f"en el lote {self.lot_id.name} ({available:,.2f})."
            )

        LotModel = self.env['stock.lot'].sudo()
        created_sublots = self.env['stock.lot']
        used_names = set()
        seq_counter = len(self.lot_id.qr_child_lot_ids) + 1

        for line in valid_lines:
            sub_name = (line.lot_name or '').strip()
            if not sub_name:
                sub_name = self._next_suggested_sublot_name(
                    self.lot_id,
                    seq_counter,
                    exclude_names=used_names,
                )
            seq_counter += 1

            if sub_name in used_names:
                raise UserError(f"El nombre de sub-lote '{sub_name}' está repetido en las líneas a generar.")
            used_names.add(sub_name)

            existing = LotModel.search([
                ('name', '=', sub_name),
                ('product_id', '=', self.lot_id.product_id.id),
            ], limit=1)
            if existing:
                raise UserError(
                    f"Ya existe un lote con el nombre '{sub_name}' para este producto. "
                    f"Usa un nombre distinto (o usa la opción Reimprimir si ya lo habías creado)."
                )

            partner = self.lot_id._get_main_customer_partner(line.partner_id or self.default_partner_id)
            sub_lot = self._create_sublot_for_delivery(
                source_lot=self.lot_id,
                origin_mo=origin_mo,
                sub_name=sub_name,
                qty=line.quantity,
                partner=partner,
            )
            created_sublots |= sub_lot

        return ReportAction.report_action(created_sublots)


class MrpQrLabelWizardLine(models.TransientModel):
    _name = 'mrp.qr.label.wizard.line'
    _description = 'Línea de División de Lote para Etiqueta QR'

    wizard_id = fields.Many2one(
        'mrp.qr.label.wizard',
        required=True,
        ondelete='cascade',
    )
    lot_name = fields.Char(
        string='Nuevo Sub-lote (Automático si vacío)',
    )
    quantity = fields.Float(
        string='Piezas de esta Entrega',
        required=True,
        default=0.0,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Cliente',
    )
