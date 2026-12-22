# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class StockLotGroup(models.Model):
    _name = 'stock.lot.group'
    _description = 'Agrupador de Código de Lote por Producto'
    _order = 'name asc, id asc'

    name = fields.Char(
        string='Código de Lote',
        required=True,
        index=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Producto',
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        required=False,
        default=lambda self: self.env.company,
        index=True,
    )
    lot_ids = fields.One2many(
        'stock.lot',
        'lot_group_id',
        string='Saldos por Fecha de Caducidad',
    )
    available_qty = fields.Float(
        string='Stock Disponible',
        compute='_compute_available_qty',
        search='_search_available_qty',
    )
    expiry_variant_count = fields.Integer(
        string='Fechas con Stock',
        compute='_compute_available_qty',
    )

    @api.constrains('name', 'product_id', 'company_id')
    def _check_unique_lot_group(self):
        for rec in self:
            domain = [
                ('id', '!=', rec.id),
                ('name', '=', rec.name),
                ('product_id', '=', rec.product_id.id),
                ('company_id', '=', rec.company_id.id if rec.company_id else False),
            ]
            if self.search_count(domain):
                raise ValidationError(_(
                    "Ya existe el código de lote agrupador '%s' para este producto y compañía."
                ) % rec.name)

    def _compute_available_qty(self):
        Quant = self.env['stock.quant']
        location_id = self.env.context.get('filter_location_id')
        for group in self:
            if not group.lot_ids:
                group.available_qty = 0.0
                group.expiry_variant_count = 0
                continue
            domain = [
                ('lot_id', 'in', group.lot_ids.ids),
                ('location_id.usage', '=', 'internal'),
            ]
            if location_id:
                domain.append(('location_id', 'child_of', location_id))
            quants = Quant.search(domain)
            lot_totals = {}
            total = 0.0
            for q in quants:
                reserved = getattr(q, 'reserved_quantity', 0.0)
                avail = q.quantity - reserved
                qty_internal = q.quantity
                if qty_internal > 0:
                    lot_totals[q.lot_id.id] = lot_totals.get(q.lot_id.id, 0.0) + qty_internal
                    total += max(avail, 0.0) if not self.env.context.get('include_reserved_qty') else qty_internal
            group.available_qty = total if total > 0 else sum(lot_totals.values())
            group.expiry_variant_count = len([lid for lid, val in lot_totals.items() if val > 0])

    def _search_available_qty(self, operator, value):
        Quant = self.env['stock.quant']
        quants = Quant.search([
            ('location_id.usage', '=', 'internal'),
            ('quantity', '>', 0),
            ('lot_id.lot_group_id', '!=', False),
        ])
        group_qty = {}
        for q in quants:
            gid = q.lot_id.lot_group_id.id
            group_qty[gid] = group_qty.get(gid, 0.0) + q.quantity

        matching_ids = []
        for gid, qty in group_qty.items():
            if operator == '>' and qty > value:
                matching_ids.append(gid)
            elif operator == '>=' and qty >= value:
                matching_ids.append(gid)
            elif operator == '=' and qty == value:
                matching_ids.append(gid)
            elif operator == '!=' and qty != value:
                matching_ids.append(gid)
            elif operator == '<' and qty < value:
                matching_ids.append(gid)
            elif operator == '<=' and qty <= value:
                matching_ids.append(gid)

        if operator == '=' and value == 0:
            return [('id', 'not in', list(group_qty.keys()))]
        return [('id', 'in', matching_ids)]

    @api.depends('name', 'product_id')
    @api.depends_context('show_group_qty')
    def _compute_display_name(self):
        show_qty = self.env.context.get('show_group_qty')
        for group in self:
            if show_qty:
                uom_rec = getattr(group.product_id, 'uom_id', False)
                uom = uom_rec.name if uom_rec else ''
                group.display_name = f"{group.name} (Total: {group.available_qty:.2f} {uom})".strip()
            else:
                group.display_name = group.name or ''
