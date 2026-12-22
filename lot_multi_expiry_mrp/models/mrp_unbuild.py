# -*- coding: utf-8 -*-
from odoo import models


class MrpUnbuild(models.Model):
    _inherit = 'mrp.unbuild'

    def _generate_move_from_existing_move(self, move, *args, **kwargs):
        """
        Al desconstruir/revertir una Orden de Fabricación, preserva la referencia
        exacta del registro de stock (Producto + Lote + Fecha de caducidad) consumido
        originalmente para devolver el saldo al lugar exacto.
        """
        new_move = super()._generate_move_from_existing_move(move, *args, **kwargs)
        if move.selected_expiry_lot_id and new_move:
            new_move.write({
                'selected_lot_group_id': move.selected_lot_group_id.id,
                'selected_expiry_lot_id': move.selected_expiry_lot_id.id,
            })
        return new_move
