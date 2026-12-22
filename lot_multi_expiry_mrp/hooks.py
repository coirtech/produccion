# -*- coding: utf-8 -*-
from odoo import api, fields, SUPERUSER_ID


def post_init_hook(*args):
    """Inicializa grupos de código de lote y fechas normalizadas para lotes históricos en Odoo 19."""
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
        domain = [
            ('name', '=', lot.name),
            ('product_id', '=', lot.product_id.id),
            ('company_id', '=', company_id),
        ]
        group = Group.search(domain, limit=1)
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
