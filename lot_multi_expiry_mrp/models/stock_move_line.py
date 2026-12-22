# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    lot_group_id = fields.Many2one(
        'stock.lot.group',
        string='Código de Lote (Grupo)',
        compute='_compute_lot_traceability_refs',
        store=True,
        index=True,
    )
    lot_code_ref = fields.Char(
        string='Código de Lote (Kardex)',
        compute='_compute_lot_traceability_refs',
        store=True,
        index=True,
        help='Código de lote guardado en el movimiento para trazabilidad y devoluciones.',
    )
    consumed_expiration_date = fields.Date(
        string='Fecha Caducidad (Kardex)',
        compute='_compute_lot_traceability_refs',
        store=True,
        index=True,
        help='Fecha exacta de caducidad registrada en este movimiento de inventario/fabricación.',
    )
    finished_lot_trace_id = fields.Many2one(
        'stock.lot',
        string='Lote Terminado Asociado',
        readonly=True,
        copy=False,
        index=True,
        help='Si este movimiento fue un consumo de Orden de Fabricación, indica el lote de producto terminado donde se utilizó.',
    )

    @api.model
    def _resolve_mo_finished_lot(self, mo):
        """
        Obtiene el lote de producto terminado de una Orden de Fabricación
        de manera compatible con Odoo 19 (lot_producing_ids / move_finished_ids)
        y versiones previas.
        """
        if not mo:
            return self.env['stock.lot']
        if 'lot_producing_ids' in mo._fields and mo.lot_producing_ids:
            return mo.lot_producing_ids[:1]
        if 'lot_producing_id' in mo._fields and mo.lot_producing_id:
            return mo.lot_producing_id
        if 'move_finished_ids' in mo._fields and mo.move_finished_ids:
            main_moves = mo.move_finished_ids.filtered(
                lambda m: m.product_id == mo.product_id and m.state != 'cancel'
            ) or mo.move_finished_ids.filtered(lambda m: m.state != 'cancel')
            lots = main_moves.move_line_ids.lot_id
            if lots:
                return lots[:1]
        return self.env['stock.lot']

    @api.depends(
        'lot_id',
        'lot_id.name',
        'lot_id.lot_group_id',
        'lot_id.expiration_date_day',
        'lot_name',
        'expiration_date',
    )
    def _compute_lot_traceability_refs(self):
        for ml in self:
            if ml.state == 'done' and ml.lot_code_ref:
                continue
            if ml.lot_id:
                ml.lot_group_id = ml.lot_id.lot_group_id
                ml.lot_code_ref = ml.lot_id.name
                ml.consumed_expiration_date = (
                    ml.lot_id.expiration_date_day
                    or (fields.Date.to_date(ml.expiration_date) if ml.expiration_date else False)
                )
            else:
                ml.lot_group_id = False
                ml.lot_code_ref = ml.lot_name or False
                ml.consumed_expiration_date = (
                    fields.Date.to_date(ml.expiration_date)
                    if ml.expiration_date
                    else False
                )

    def _create_and_assign_production_lot(self):
        """
        Sobrescribe la asignación en recepciones/ingresos si el método es invocado:
        - Si el producto maneja Fecha de Caducidad: separa o suma existencias por la
          combinación única (Producto + Código de Lote + Fecha de Caducidad).
        - Si el producto NO maneja Fecha de Caducidad: delega al flujo estándar.
        """
        expiry_lines = self.filtered(
            lambda ml: ml.product_id.use_expiration_date
            and ml.product_id.tracking == 'lot'
            and ml.lot_name
            and ml.expiration_date
        )
        standard_lines = self - expiry_lines

        if standard_lines and hasattr(super(), '_create_and_assign_production_lot'):
            super(StockMoveLine, standard_lines)._create_and_assign_production_lot()

        Lot = self.env['stock.lot']
        for ml in expiry_lines:
            lot = Lot.find_or_create_lot_with_expiry(
                company_id=ml.company_id.id,
                product=ml.product_id,
                lot_code=ml.lot_name,
                expiration_dt=ml.expiration_date,
            )
            ml.lot_id = lot.id

    def _action_done(self):
        """
        1. En recepciones (incoming): resuelve la combinación exacta
           (Producto + Código de Lote + Fecha de caducidad) tanto cuando se captura
           lot_name como cuando se selecciona un lot_id existente con otra fecha,
           evitando sobrescribir saldos/fechas anteriores.
        2. En devoluciones/reversiones: si el movimiento proviene de un movimiento original
           con par (recorded_lot_code + recorded_expiration_date), garantiza que el stock
           regrese exactamente a esa misma combinación Producto + Lote + Fecha de caducidad.
        3. En consumos y cierres de Orden de Fabricación: fija de forma inmutable en Kardex
           el lote, la fecha de caducidad exacta y el lote de producto terminado resultante.
        """
        Lot = self.env['stock.lot']
        for ml in self:
            if ml.state in ('done', 'cancel') or not ml.product_id.use_expiration_date:
                continue

            picking_code = getattr(ml, 'picking_code', False) or getattr(ml.move_id, 'picking_code', False)

            # Caso A1: Ingreso con texto lot_name + expiration_date
            if not ml.lot_id and ml.lot_name and ml.expiration_date and ml.product_id.tracking == 'lot':
                target_lot = Lot.find_or_create_lot_with_expiry(
                    company_id=ml.company_id.id,
                    product=ml.product_id,
                    lot_code=ml.lot_name,
                    expiration_dt=ml.expiration_date,
                )
                ml.lot_id = target_lot.id

            # Caso A2: Ingreso donde seleccionaron lot_id existente pero capturaron otra fecha de caducidad
            elif picking_code == 'incoming' and ml.lot_id and ml.expiration_date and ml.product_id.tracking == 'lot':
                new_day = fields.Date.to_date(ml.expiration_date)
                old_day = ml.lot_id.expiration_date_day
                if (old_day and new_day != old_day) or (not old_day and ml.lot_id.internal_available_qty > 0):
                    target_lot = Lot.find_or_create_lot_with_expiry(
                        company_id=ml.company_id.id,
                        product=ml.product_id,
                        lot_code=ml.lot_id.name,
                        expiration_dt=ml.expiration_date,
                    )
                    ml.lot_id = target_lot.id

            # Caso B: Devolución / cancelación con movimiento origen trazado
            origin_move = ml.move_id.origin_returned_move_id
            if origin_move and not ml.lot_id and origin_move.recorded_lot_code:
                returned_lot = Lot.find_or_create_lot_with_expiry(
                    company_id=ml.company_id.id,
                    product=ml.product_id,
                    lot_code=origin_move.recorded_lot_code,
                    expiration_dt=origin_move.recorded_expiration_date,
                )
                ml.lot_id = returned_lot.id

        res = super()._action_done()

        # Fijar snapshot inmutable de trazabilidad en Kardex al cerrar movimiento
        for ml in self.filtered(lambda l: l.state == 'done'):
            updates = {}
            if ml.lot_id:
                if not ml.lot_code_ref:
                    updates['lot_code_ref'] = ml.lot_id.name
                if not ml.consumed_expiration_date and ml.lot_id.expiration_date_day:
                    updates['consumed_expiration_date'] = ml.lot_id.expiration_date_day

            raw_mo = ml.move_id.raw_material_production_id
            if raw_mo and not ml.finished_lot_trace_id:
                finished_lot = self._resolve_mo_finished_lot(raw_mo)
                if finished_lot:
                    updates['finished_lot_trace_id'] = finished_lot.id

            if updates:
                super(StockMoveLine, ml).write(updates)

            # Si esta línea es la entrada del producto terminado de la OF, propagar su lote a los consumos
            finished_mo = getattr(ml.move_id, 'production_id', False)
            if finished_mo and ml.lot_id and ml.product_id == finished_mo.product_id:
                raw_lines_to_link = finished_mo.move_raw_ids.move_line_ids.filtered(
                    lambda rl: rl.state == 'done' and not rl.finished_lot_trace_id
                )
                if raw_lines_to_link:
                    super(StockMoveLine, raw_lines_to_link).write({
                        'finished_lot_trace_id': ml.lot_id.id,
                    })

        return res
