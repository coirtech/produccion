import re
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
        "move_id.invoice_origin",
        "move_id.reversed_entry_id.invoice_origin",
        "move_id.ref",
    )
    def _compute_followup_sale_info(self):
        SaleOrder = self.env["sale.order"].sudo()

        candidate_tokens = set()
        for aml in self:
            move = aml.move_id
            for raw_text in (
                move.invoice_origin,
                move.reversed_entry_id.invoice_origin if move.reversed_entry_id else False,
                move.ref,
            ):
                if raw_text:
                    for token in re.split(r"[,;\s()]+", raw_text):
                        clean = token.strip()
                        if len(clean) >= 3:
                            candidate_tokens.add(clean)

        so_by_name = {}
        if candidate_tokens:
            matched_sos = SaleOrder.search([("name", "in", list(candidate_tokens))])
            so_by_name = {so.name: so for so in matched_sos}

        for aml in self:
            move = aml.move_id
            sale_orders = move.invoice_line_ids.sale_line_ids.order_id

            if not sale_orders and move.reversed_entry_id:
                sale_orders = move.reversed_entry_id.invoice_line_ids.sale_line_ids.order_id

            so = sale_orders[:1]

            # Respaldo por invoice_origin o ref si la factura se vinculó por texto
            if not so:
                for raw_text in (
                    move.invoice_origin,
                    move.reversed_entry_id.invoice_origin if move.reversed_entry_id else False,
                    move.ref,
                ):
                    if raw_text:
                        for token in re.split(r"[,;\s()]+", raw_text):
                            clean = token.strip()
                            if clean in so_by_name:
                                so = so_by_name[clean]
                                break
                    if so:
                        break

            aml.followup_sale_order_id = so.id if so else False

            if so and so.client_order_ref:
                aml.followup_client_order_ref = so.client_order_ref
            else:
                aml.followup_client_order_ref = move.ref or False

    def _is_excluded_from_followup(self):
        self.ensure_one()
        for fname in ("no_followup", "exclude_from_followup"):
            if fname in self._fields:
                return bool(self[fname])
        return False

    def _get_applied_partials_for_followup(self):
        self.ensure_one()
        applied = []
        is_foreign = bool(self.currency_id and self.currency_id != self.company_currency_id)

        partials = self.matched_credit_ids if self.balance > 0 else self.matched_debit_ids
        for partial in partials:
            counterpart = partial.credit_move_id if self.balance > 0 else partial.debit_move_id
            if is_foreign:
                partial_curr = (
                    getattr(partial, "credit_currency_id", False)
                    if self.balance > 0
                    else getattr(partial, "debit_currency_id", False)
                )
                if partial_curr == self.currency_id:
                    amt = (
                        partial.credit_amount_currency
                        if self.balance > 0
                        else partial.debit_amount_currency
                    )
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
