import re
from odoo import api, fields, models


def scrub_order_tokens_from_text(text, tokens):
    """Elimina folios de OV / OC / Referencias de una etiqueta para dejar limpio el PDF."""
    if not text or not tokens:
        return text
    cleaned = text
    sorted_tokens = sorted({t.strip() for t in tokens if t and len(t.strip()) >= 3}, key=len, reverse=True)
    for tok in sorted_tokens:
        escaped = re.escape(tok)
        # Eliminar versiones entre paréntesis o corchetes primero: (S01908), [P00120]
        cleaned = re.sub(r"\(\s*" + escaped + r"\s*\)", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\[\s*" + escaped + r"\s*\]", "", cleaned, flags=re.IGNORECASE)
        # Eliminar el token como palabra o segmento aislado (sin romper folios contables con /)
        cleaned = re.sub(r"(?<![A-Za-z0-9/])" + escaped + r"(?![A-Za-z0-9/])", "", cleaned, flags=re.IGNORECASE)

    # Limpiar separadores huérfanos y espacios múltiples
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    cleaned = re.sub(r"^[-:|,/\s]+", "", cleaned).strip()
    cleaned = re.sub(r"[-:|,/\s]+$", "", cleaned).strip()
    cleaned = re.sub(r"\s+-\s+-\s+", " - ", cleaned)
    return cleaned or text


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
    followup_purchase_order_id = fields.Many2one(
        comodel_name="purchase.order",
        string="Orden de Compra",
        compute="_compute_followup_sale_info",
        store=True,
        index=True,
    )
    followup_vendor_ref = fields.Char(
        string="Ref. Proveedor",
        compute="_compute_followup_sale_info",
        store=True,
        index=True,
    )

    @api.depends(
        "move_id.invoice_line_ids.sale_line_ids.order_id",
        "move_id.invoice_line_ids.sale_line_ids.order_id.client_order_ref",
        "move_id.reversed_entry_id.invoice_line_ids.sale_line_ids.order_id",
        "move_id.invoice_line_ids.purchase_line_id.order_id",
        "move_id.invoice_line_ids.purchase_line_id.order_id.partner_ref",
        "move_id.reversed_entry_id.invoice_line_ids.purchase_line_id.order_id",
        "move_id.invoice_origin",
        "move_id.reversed_entry_id.invoice_origin",
        "move_id.ref",
    )
    def _compute_followup_sale_info(self):
        SaleOrder = self.env["sale.order"].sudo()
        PurchaseOrder = self.env["purchase.order"].sudo()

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
        po_by_name = {}
        if candidate_tokens:
            token_list = list(candidate_tokens)
            matched_sos = SaleOrder.search([("name", "in", token_list)])
            so_by_name = {so.name: so for so in matched_sos}
            matched_pos = PurchaseOrder.search([("name", "in", token_list)])
            po_by_name = {po.name: po for po in matched_pos}

        for aml in self:
            move = aml.move_id
            payment = aml.payment_id or getattr(move, "origin_payment_id", False)

            # --- 1. ORDEN DE VENTA (CLIENTES) ---
            sale_orders = move.invoice_line_ids.sale_line_ids.order_id
            if not sale_orders and move.reversed_entry_id:
                sale_orders = move.reversed_entry_id.invoice_line_ids.sale_line_ids.order_id

            so = sale_orders[:1]
            if not so and payment and getattr(payment, "followup_sale_order_id", False):
                so = payment.followup_sale_order_id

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

            # --- 2. ORDEN DE COMPRA (PROVEEDORES) ---
            purchase_orders = move.invoice_line_ids.purchase_line_id.order_id
            if not purchase_orders and move.reversed_entry_id:
                purchase_orders = move.reversed_entry_id.invoice_line_ids.purchase_line_id.order_id

            po = purchase_orders[:1]
            if not po and payment and getattr(payment, "followup_purchase_order_id", False):
                po = payment.followup_purchase_order_id

            if not po:
                for raw_text in (
                    move.invoice_origin,
                    move.reversed_entry_id.invoice_origin if move.reversed_entry_id else False,
                    move.ref,
                ):
                    if raw_text:
                        for token in re.split(r"[,;\s()]+", raw_text):
                            clean = token.strip()
                            if clean in po_by_name:
                                po = po_by_name[clean]
                                break
                    if po:
                        break

            aml.followup_purchase_order_id = po.id if po else False
            if po and po.partner_ref:
                aml.followup_vendor_ref = po.partner_ref
            else:
                aml.followup_vendor_ref = move.ref or False

    def _get_effective_order(self, mode="sale"):
        """Obtiene la OV u OC directa o heredada por conciliación de pago."""
        self.ensure_one()
        field_name = "followup_sale_order_id" if mode == "sale" else "followup_purchase_order_id"
        order = self[field_name]
        if order:
            return order

        # Si es un pago o nota parcialmente conciliada con una sola OV/OC, asignarlo a esa orden
        counterparts = (
            self.matched_debit_ids.mapped("debit_move_id")
            | self.matched_credit_ids.mapped("credit_move_id")
        )
        orders = counterparts.mapped(field_name)
        return orders[:1] if len(orders) == 1 else self.env["sale.order" if mode == "sale" else "purchase.order"]

    def _is_excluded_from_followup(self):
        self.ensure_one()
        for fname in ("no_followup", "exclude_from_followup"):
            if fname in self._fields:
                return bool(self[fname])
        return False

    def _get_applied_partials_for_followup(self):
        """Devuelve los pagos/notas aplicados parcialmente a este apunte contable
        en la moneda original del documento (soporta tanto CxC como CxP multimoneda)."""
        self.ensure_one()
        applied = []
        is_foreign = bool(self.currency_id and self.currency_id != self.company_currency_id)

        # balance > 0 (ej. factura cliente): se reduce con matched_credit_ids; este AML es debit_move_id
        # balance < 0 (ej. factura proveedor): se reduce con matched_debit_ids; este AML es credit_move_id
        is_debit_side = self.balance > 0
        partials = self.matched_credit_ids if is_debit_side else self.matched_debit_ids

        for partial in partials:
            counterpart = partial.credit_move_id if is_debit_side else partial.debit_move_id
            if is_foreign:
                own_partial_curr = (
                    getattr(partial, "debit_currency_id", False)
                    if is_debit_side
                    else getattr(partial, "credit_currency_id", False)
                )
                if own_partial_curr == self.currency_id:
                    amt = (
                        partial.debit_amount_currency
                        if is_debit_side
                        else partial.credit_amount_currency
                    )
                else:
                    amt = partial.amount
            else:
                amt = partial.amount

            applied.append({
                "aml_id": counterpart.id,
                "move_name": counterpart.move_id.name or counterpart.name or "",
                "date": counterpart.date,
                "ref": counterpart.ref or "",
                "amount": amt,
                "currency": self.currency_id or self.company_currency_id,
            })
        return applied
