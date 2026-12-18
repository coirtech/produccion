from odoo import api, fields, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    followup_sale_order_id = fields.Many2one(
        comodel_name="sale.order",
        string="Orden de Venta",
        compute="_compute_followup_sale_info",
        store=True,
        index=True,
    )
    followup_client_order_ref = fields.Char(
        string="OC Cliente",
        compute="_compute_followup_sale_info",
        store=True,
        index=True,
    )

    @api.depends(
        "move_id.invoice_line_ids.sale_line_ids.order_id",
        "move_id.invoice_line_ids.sale_line_ids.order_id.client_order_ref",
        "move_id.reversed_entry_id.invoice_line_ids.sale_line_ids.order_id",
        "move_id.ref",
    )
    def _compute_followup_sale_info(self):
        for aml in self:
            move = aml.move_id
            sale_orders = move.invoice_line_ids.sale_line_ids.order_id

            # Si es una Nota de Crédito generada desde una factura, heredar la OV de la factura origen
            if not sale_orders and move.reversed_entry_id:
                sale_orders = move.reversed_entry_id.invoice_line_ids.sale_line_ids.order_id

            # Relación 1 OV -> 1 o N facturas: tomamos la OV vinculada
            so = sale_orders[:1]
            aml.followup_sale_order_id = so.id if so else False

            if so and so.client_order_ref:
                aml.followup_client_order_ref = so.client_order_ref
            else:
                aml.followup_client_order_ref = move.ref or False

    def _is_excluded_from_followup(self):
        """Compatibilidad entre revisiones de Odoo 17/18/19 para líneas excluidas de seguimiento."""
        self.ensure_one()
        for fname in ("no_followup", "blocked", "exclude_from_followup"):
            if fname in self._fields:
                return bool(self[fname])
        return False

    def _get_applied_partials_for_followup(self):
        """Devuelve los pagos/notas aplicados parcialmente a este apunte contable
        en la moneda original del documento para mostrarlos debajo de la factura."""
        self.ensure_one()
        applied = []
        is_foreign = bool(self.currency_id and self.currency_id != self.company_currency_id)

        # Para cuentas por cobrar: un cargo (debit > 0) se reduce con matched_credit_ids
        partials = self.matched_credit_ids if self.balance > 0 else self.matched_debit_ids
        for partial in partials:
            counterpart = partial.credit_move_id if self.balance > 0 else partial.debit_move_id
            if is_foreign:
                partial_curr = getattr(partial, "credit_currency_id", False) if self.balance > 0 else getattr(partial, "debit_currency_id", False)
                if partial_curr == self.currency_id:
                    amt = partial.credit_amount_currency if self.balance > 0 else partial.debit_amount_currency
                else:
                    amt = partial.amount
            else:
                amt = partial.amount
            applied.append({
                "move_name": counterpart.move_id.name or counterpart.name or "",
                "date": counterpart.date,
                "ref": counterpart.ref or "",
                "amount": amt,
                "currency": self.currency_id or self.company_currency_id,
            })
        return applied
