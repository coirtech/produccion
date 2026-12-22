# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StockLot(models.Model):
    _inherit = 'stock.lot'
    _order = 'expiration_date asc, name asc, id asc'

    lot_group_id = fields.Many2one(
        'stock.lot.group',
        string='Código de Lote Base',
        index=True,
        ondelete='restrict',
    )
    expiration_date_day = fields.Date(
        string='Fecha de Caducidad (Día)',
        compute='_compute_expiration_date_day',
        store=True,
        index=True,
    )
    internal_available_qty = fields.Float(
        string='Disponible en Almacén',
        compute='_compute_internal_available_qty',
        search='_search_internal_available_qty',
        digits='Product Unit of Measure',
    )

    @api.depends('expiration_date')
    def _compute_expiration_date_day(self):
        for lot in self:
            lot.expiration_date_day = (
                fields.Date.to_date(lot.expiration_date)
                if lot.expiration_date
                else False
            )

    def _compute_internal_available_qty(self):
        Quant = self.env['stock.quant']
        location_id = self.env.context.get('filter_location_id')
        for lot in self:
            domain = [
                ('lot_id', '=', lot.id),
                ('location_id.usage', '=', 'internal'),
            ]
            if location_id:
                domain.append(('location_id', 'child_of', location_id))
            quants = Quant.search(domain)
            lot.internal_available_qty = sum(q.quantity for q in quants)

    def _search_internal_available_qty(self, operator, value):
        Quant = self.env['stock.quant']
        quants = Quant.search([
            ('location_id.usage', '=', 'internal'),
            ('quantity', '>', 0),
            ('lot_id', '!=', False),
        ])
        lot_qty = {}
        for q in quants:
            lot_qty[q.lot_id.id] = lot_qty.get(q.lot_id.id, 0.0) + q.quantity

        matching_ids = []
        for lid, qty in lot_qty.items():
            if operator == '>' and qty > value:
                matching_ids.append(lid)
            elif operator == '>=' and qty >= value:
                matching_ids.append(lid)
            elif operator == '=' and qty == value:
                matching_ids.append(lid)
            elif operator == '!=' and qty != value:
                matching_ids.append(lid)
            elif operator == '<' and qty < value:
                matching_ids.append(lid)
            elif operator == '<=' and qty <= value:
                matching_ids.append(lid)

        if operator == '=' and value == 0:
            return [('id', 'not in', list(lot_qty.keys()))]
        return [('id', 'in', matching_ids)]

    def _ensure_lot_group(self):
        Group = self.env['stock.lot.group'].sudo()
        for lot in self:
            if not lot.name or not lot.product_id:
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
            if lot.lot_group_id != group:
                super(StockLot, lot).write({'lot_group_id': group.id})

    @api.model_create_multi
    def create(self, vals_list):
        lots = super().create(vals_list)
        lots._ensure_lot_group()
        return lots

    def write(self, vals):
        res = super().write(vals)
        if any(k in vals for k in ('name', 'product_id', 'company_id')):
            self._ensure_lot_group()
        return res

    @api.depends('name', 'expiration_date_day', 'product_id.use_expiration_date')
    def _compute_display_name(self):
        super()._compute_display_name()
        only_expiry = self.env.context.get('only_expiry_label')
        show_qty = self.env.context.get('show_expiry_qty')
        for lot in self:
            use_exp = lot.product_id.use_expiration_date
            date_str = (
                lot.expiration_date_day.strftime('%d/%m/%Y')
                if lot.expiration_date_day
                else 'Sin fecha'
            )
            uom_rec = getattr(lot.product_id, 'uom_id', False)
            uom = uom_rec.name if uom_rec else ''
            if only_expiry:
                label = date_str if use_exp else (lot.name or '')
                if show_qty:
                    label = f"{label} ({lot.internal_available_qty:.2f} {uom})".strip()
                lot.display_name = label
            else:
                if use_exp and lot.expiration_date_day:
                    base = f"{lot.name} [Cad: {date_str}]"
                else:
                    base = lot.display_name or lot.name or ''
                if show_qty:
                    base = f"{base} ({lot.internal_available_qty:.2f} {uom})".strip()
                lot.display_name = base

    @api.model
    def find_or_create_lot_with_expiry(self, company_id, product, lot_code, expiration_dt):
        """
        Obtiene o crea el registro de stock único para la combinación:
        Producto + Lote + Fecha de caducidad (si el producto maneja caducidad por lotes).
        """
        company_domain = (
            ['|', ('company_id', '=', company_id), ('company_id', '=', False)]
            if company_id
            else [('company_id', '=', False)]
        )
        # Números de serie únicos o productos sin caducidad mantienen lógica tradicional
        if product.tracking == 'serial' or not product.use_expiration_date or not expiration_dt:
            lot = self.search(company_domain + [
                ('product_id', '=', product.id),
                ('name', '=', lot_code),
            ], limit=1)
            if not lot:
                create_vals = {
                    'product_id': product.id,
                    'name': lot_code,
                }
                if company_id:
                    create_vals['company_id'] = company_id
                if expiration_dt:
                    create_vals['expiration_date'] = fields.Datetime.to_datetime(expiration_dt)
                lot = self.create(create_vals)
            return lot

        target_day = fields.Date.to_date(expiration_dt)
        lot = self.search(company_domain + [
            ('product_id', '=', product.id),
            ('name', '=', lot_code),
            ('expiration_date_day', '=', target_day),
        ], limit=1)
        if not lot:
            exp_datetime = fields.Datetime.to_datetime(expiration_dt)
            create_vals = {
                'product_id': product.id,
                'name': lot_code,
                'expiration_date': exp_datetime,
            }
            if company_id:
                create_vals['company_id'] = company_id
            lot = self.create(create_vals)
        return lot
