# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class StockMove(models.Model):
    _inherit = 'stock.move'

    product_use_expiration = fields.Boolean(
        related='product_id.use_expiration_date',
        string='Usa Fecha de Caducidad',
    )
    product_tracking = fields.Selection(
        related='product_id.tracking',
        string='Seguimiento Producto',
    )
    selected_lot_group_id = fields.Many2one(
        'stock.lot.group',
        string='Lote',
        domain="[('product_id', '=', product_id), ('available_qty', '>', 0)]",
        help='Selecciona el código de lote con existencias disponibles.',
    )
    selected_expiry_lot_id = fields.Many2one(
        'stock.lot',
        string='Fecha de Caducidad',
        domain="[('product_id', '=', product_id), ('lot_group_id', '=', selected_lot_group_id), ('internal_available_qty', '>', 0)]",
        help='Selecciona la fecha de caducidad específica del lote (ordenada por FEFO).',
    )
    recorded_lot_code = fields.Char(
        string='Código Lote Asignado',
        compute='_compute_recorded_lot_expiry',
        store=True,
        index=True,
    )
    recorded_expiration_date = fields.Date(
        string='Caducidad Asignada',
        compute='_compute_recorded_lot_expiry',
        store=True,
        index=True,
    )

    def _get_move_uom(self):
        self.ensure_one()
        for fname in ('product_uom', 'uom_id', 'product_uom_id'):
            if fname in self._fields:
                return getattr(self, fname)
        return getattr(self.product_id, 'uom_id', False)

    @api.depends(
        'selected_expiry_lot_id',
        'selected_expiry_lot_id.name',
        'selected_expiry_lot_id.expiration_date_day',
        'move_line_ids.lot_id',
        'move_line_ids.consumed_expiration_date',
    )
    def _compute_recorded_lot_expiry(self):
        for move in self:
            if move.selected_expiry_lot_id:
                move.recorded_lot_code = move.selected_expiry_lot_id.name
                move.recorded_expiration_date = move.selected_expiry_lot_id.expiration_date_day
            elif len(move.move_line_ids.lot_id) == 1:
                lot = move.move_line_ids.lot_id
                move.recorded_lot_code = lot.name
                move.recorded_expiration_date = lot.expiration_date_day
            else:
                move.recorded_lot_code = False
                move.recorded_expiration_date = False

    @api.onchange('product_id')
    def _onchange_product_reset_lot_expiry(self):
        for move in self:
            if move.selected_lot_group_id and move.selected_lot_group_id.product_id != move.product_id:
                move.selected_lot_group_id = False
                move.selected_expiry_lot_id = False

    @api.onchange('selected_lot_group_id')
    def _onchange_selected_lot_group_id(self):
        """
        Ordena las fechas disponibles por FEFO (próxima a vencer primero).
        Si el lote solo tiene una fecha con stock (o el producto no usa caducidad),
        la selecciona automáticamente.
        """
        for move in self:
            if not move.selected_lot_group_id:
                move.selected_expiry_lot_id = False
                continue

            candidates = self.env['stock.lot'].search([
                ('product_id', '=', move.product_id.id),
                ('lot_group_id', '=', move.selected_lot_group_id.id),
                ('internal_available_qty', '>', 0),
            ], order='expiration_date asc, id asc')

            if not candidates:
                move.selected_expiry_lot_id = False
            elif len(candidates) == 1 or not move.product_id.use_expiration_date:
                move.selected_expiry_lot_id = candidates[0]
            else:
                if move.selected_expiry_lot_id not in candidates:
                    move.selected_expiry_lot_id = candidates[0]

    def _validate_selected_expiry_lot_stock(self):
        for move in self:
            if not move.raw_material_production_id or not move.selected_expiry_lot_id:
                continue
            if move.state in ('done', 'cancel'):
                continue
            target_lot = move.selected_expiry_lot_id
            avail = target_lot.with_context(filter_location_id=move.location_id.id).internal_available_qty
            move_uom = move._get_move_uom()
            uom_name = move_uom.name if move_uom else ''
            if avail < move.product_uom_qty:
                date_label = (
                    target_lot.expiration_date_day.strftime('%d/%m/%Y')
                    if target_lot.expiration_date_day
                    else _('Sin fecha')
                )
                raise ValidationError(_(
                    "Stock insuficiente para '%(prod)s' en el lote '%(lot)s' con fecha de caducidad %(date)s.\n"
                    "Requerido: %(req).2f %(uom)s | Disponible en esa fecha: %(avail).2f %(uom)s."
                ) % {
                    'prod': move.product_id.display_name,
                    'lot': target_lot.name,
                    'date': date_label,
                    'req': move.product_uom_qty,
                    'avail': avail,
                    'uom': uom_name,
                })

    def _sync_move_lines_with_selected_expiry_lot(self):
        """
        Asegura que el consumo/reserva en la Orden de Fabricación descuente
        estrictamente del registro que coincide con Producto + Lote + Fecha de caducidad.
        """
        Quant = self.env['stock.quant']
        MoveLine = self.env['stock.move.line']
        has_quantity_field = 'quantity' in MoveLine._fields
        has_picked_field = 'picked' in MoveLine._fields

        for move in self:
            if not move.raw_material_production_id or not move.selected_expiry_lot_id:
                continue
            move._validate_selected_expiry_lot_stock()
            # Mientras la orden esté en borrador aún no se crean move_lines; se sincronizan al confirmar/asignar
            if move.state in ('draft', 'done', 'cancel'):
                continue

            target_lot = move.selected_expiry_lot_id
            move_uom = move._get_move_uom()
            quant = Quant.search([
                ('product_id', '=', move.product_id.id),
                ('lot_id', '=', target_lot.id),
                ('location_id', 'child_of', move.location_id.id),
                ('quantity', '>', 0),
            ], order='in_date asc, id asc', limit=1)
            chosen_location = quant.location_id if quant else move.location_id

            open_lines = move.move_line_ids.filtered(lambda l: l.state not in ('done', 'cancel'))
            if len(open_lines) > 1:
                open_lines[1:].unlink()
                open_lines = open_lines[:1]

            if open_lines:
                update_vals = {
                    'lot_id': target_lot.id,
                    'location_id': chosen_location.id,
                }
                if has_quantity_field:
                    update_vals['quantity'] = move.product_uom_qty
                elif 'qty_done' in MoveLine._fields:
                    update_vals['qty_done'] = move.product_uom_qty
                if has_picked_field:
                    update_vals['picked'] = True
                open_lines.write(update_vals)
            else:
                ml_vals = None
                if hasattr(move, '_prepare_move_line_vals'):
                    try:
                        ml_vals = move._prepare_move_line_vals(
                            quantity=move.product_uom_qty,
                            reserved_quant=quant or False,
                        )
                    except TypeError:
                        ml_vals = move._prepare_move_line_vals(quantity=move.product_uom_qty)

                if not ml_vals:
                    ml_vals = {
                        'move_id': move.id,
                        'company_id': move.company_id.id,
                        'product_id': move.product_id.id,
                        'location_id': chosen_location.id,
                        'location_dest_id': move.location_dest_id.id,
                        'picking_id': move.picking_id.id,
                    }
                    for uom_fname in ('product_uom_id', 'uom_id', 'product_uom'):
                        if uom_fname in MoveLine._fields and move_uom:
                            ml_vals[uom_fname] = move_uom.id
                            break
                    if 'production_id' in MoveLine._fields and move.raw_material_production_id:
                        ml_vals['production_id'] = move.raw_material_production_id.id

                ml_vals['lot_id'] = target_lot.id
                ml_vals['location_id'] = chosen_location.id
                if has_quantity_field:
                    ml_vals['quantity'] = move.product_uom_qty
                elif 'qty_done' in MoveLine._fields:
                    ml_vals['qty_done'] = move.product_uom_qty
                if has_picked_field:
                    ml_vals['picked'] = True

                MoveLine.create(ml_vals)

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        moves.filtered(lambda m: m.selected_expiry_lot_id)._sync_move_lines_with_selected_expiry_lot()
        return moves

    def write(self, vals):
        res = super().write(vals)
        if 'selected_expiry_lot_id' in vals or 'product_uom_qty' in vals:
            self.filtered(lambda m: m.selected_expiry_lot_id)._sync_move_lines_with_selected_expiry_lot()
        return res

    def _action_assign(self, *args, **kwargs):
        custom_moves = self.filtered(
            lambda m: m.raw_material_production_id and m.selected_expiry_lot_id
        )
        standard_moves = self - custom_moves
        res = True
        if standard_moves:
            res = super(StockMove, standard_moves)._action_assign(*args, **kwargs)
        if custom_moves:
            custom_moves._sync_move_lines_with_selected_expiry_lot()
        return res

    def _action_done(self, *args, **kwargs):
        custom_moves = self.filtered(
            lambda m: m.raw_material_production_id
            and m.selected_expiry_lot_id
            and m.state not in ('done', 'cancel')
        )
        if custom_moves:
            custom_moves._sync_move_lines_with_selected_expiry_lot()
        return super()._action_done(*args, **kwargs)

    def _prepare_move_split_vals(self, *args, **kwargs):
        vals = super()._prepare_move_split_vals(*args, **kwargs)
        if self.selected_lot_group_id:
            vals['selected_lot_group_id'] = self.selected_lot_group_id.id
        if self.selected_expiry_lot_id:
            vals['selected_expiry_lot_id'] = self.selected_expiry_lot_id.id
        return vals
