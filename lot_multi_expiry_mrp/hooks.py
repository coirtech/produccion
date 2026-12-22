# -*- coding: utf-8 -*-
from odoo import api, fields, SUPERUSER_ID


def post_init_hook(*args):
    """Inicializa grupos de código de lote, fechas normalizadas y trazabilidad histórica en Odoo 19."""
    if len(args) == 1:
        env = args[0]
    else:
        cr, _registry = args[0], args[1]
        env = api.Environment(cr, SUPERUSER_ID, {})

    Lot = env['stock.lot'].sudo()
    Group = env['stock.lot.group'].sudo()

    lots = Lot.search([])
    for lot in lots:
        if not lot.product_id or not lot.name:
            continue
        company_id = lot.company_id.id if lot.company_id else False
        group = Group.search([
            ('name', '=', lot.name),
            ('product_id', '=', lot.product_id.id),
            ('company_id', '=', company_id),
        ], limit=1)
        if not group:
            group = Group.create({
                'name': lot.name,
                'product_id': lot.product_id.id,
                'company_id': company_id,
            })
        vals = {'lot_group_id': group.id}
        if lot.expiration_date:
            vals['expiration_date_day'] = fields.Date.to_date(lot.expiration_date)
        lot.write(vals)

    # Poblar trazabilidad hacia lote terminado en consumos históricos ya cerrados
    MoveLine = env['stock.move.line'].sudo()
    done_raw_lines = MoveLine.search([
        ('state', '=', 'done'),
        ('move_id.raw_material_production_id', '!=', False),
        ('finished_lot_trace_id', '=', False),
    ])
    for ml in done_raw_lines:
        finished_lot = ml._resolve_mo_finished_lot(ml.move_id.raw_material_production_id)
        if finished_lot:
            ml.write({'finished_lot_trace_id': finished_lot.id})
