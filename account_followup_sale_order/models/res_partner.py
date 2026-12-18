from collections import defaultdict
from odoo import api, fields, models
from .account_move_line import scrub_order_tokens_from_text


class ResPartner(models.Model):
    _inherit = "res.partner"

    # --- Filtros de Clientes (Órdenes de Venta) ---
    followup_filter_so_id = fields.Many2one(
        comodel_name="sale.order",
        string="Filtrar por OV (Individual)",
    )
    followup_filter_so_ids = fields.Many2many(
        comodel_name="sale.order",
        relation="res_partner_followup_filter_so_rel",
        column1="partner_id",
        column2="sale_order_id",
        string="Órdenes de Venta (OV)",
        domain="[('id', 'in', followup_available_so_ids)]",
        help="Selecciona una o varias Órdenes de Venta.",
    )
    followup_available_so_ids = fields.Many2many(
        comodel_name="sale.order",
        compute="_compute_followup_available_order_ids",
    )
    followup_filter_po_ref = fields.Char(
        string="Folio OV / OC Cliente",
        help="Escribe uno o varios folios separados por coma (ej. S02525, PO-9988).",
    )

    # --- Filtros de Proveedores (Órdenes de Compra) ---
    followup_filter_po_ids = fields.Many2many(
        comodel_name="purchase.order",
        relation="res_partner_followup_filter_po_rel",
        column1="partner_id",
        column2="purchase_order_id",
        string="Órdenes de Compra (OC)",
        domain="[('id', 'in', followup_available_po_ids)]",
        help="Selecciona una o varias Órdenes de Compra del proveedor.",
    )
    followup_available_po_ids = fields.Many2many(
        comodel_name="purchase.order",
        compute="_compute_followup_available_order_ids",
    )
    followup_filter_vendor_ref = fields.Char(
        string="Folio OC / Ref. Proveedor",
        help="Escribe uno o varios folios separados por coma (ej. P00120, FAC-889).",
    )

    # --- Interruptores compartidos ---
    followup_show_orders_in_pdf = fields.Boolean(
        string="Mostrar órdenes en PDF",
        default=False,
        help="Desactivado por defecto: al imprimir el PDF se ocultan los folios de OV/OC en facturas y pagos.",
    )
    followup_include_reconciled = fields.Boolean(
        string="Incluir facturas y pagos ya liquidados",
        default=False,
        help="Actívalo si deseas ver también facturas y pagos 100% conciliados de la orden.",
    )

    # --- Vistas HTML renderizadas ---
    followup_grouped_html = fields.Html(
        string="Estado de Cuenta Cliente por OV",
        compute="_compute_followup_grouped_html",
        sanitize=False,
    )
    followup_po_grouped_html = fields.Html(
        string="Estado de Cuenta Proveedor por OC",
        compute="_compute_followup_po_grouped_html",
        sanitize=False,
    )

    @api.depends("commercial_partner_id", "followup_include_reconciled")
    def _compute_followup_available_order_ids(self):
        for partner in self:
            sale_amls = partner._get_open_followup_base_amls(
                mode="sale", include_reconciled=partner.followup_include_reconciled
            )
            so_ids = set(sale_amls.mapped("followup_sale_order_id").ids)
            for aml in sale_amls:
                eff = aml._get_effective_order(mode="sale")
                if eff:
                    so_ids.add(eff.id)
            partner.followup_available_so_ids = [(6, 0, list(so_ids))]

            purchase_amls = partner._get_open_followup_base_amls(
                mode="purchase", include_reconciled=partner.followup_include_reconciled
            )
            po_ids = set(purchase_amls.mapped("followup_purchase_order_id").ids)
            for aml in purchase_amls:
                eff = aml._get_effective_order(mode="purchase")
                if eff:
                    po_ids.add(eff.id)
            partner.followup_available_po_ids = [(6, 0, list(po_ids))]

    def _get_statement_today_str(self):
        return fields.Date.context_today(self).strftime("%Y-%m-%d")

    def _get_active_filter_so_names_str(self):
        self.ensure_one()
        ids = self._get_active_filter_so_ids()
        if not ids:
            return ""
        return ", ".join(self.env["sale.order"].browse(ids).mapped("name"))

    def _get_active_filter_po_names_str(self):
        self.ensure_one()
        ids = self._get_active_filter_po_ids()
        if not ids:
            return ""
        return ", ".join(self.env["purchase.order"].browse(ids).mapped("name"))

    def action_clear_followup_so_filters(self):
        self.ensure_one()
        self.write({
            "followup_filter_so_id": False,
            "followup_filter_so_ids": [(5, 0, 0)],
            "followup_filter_po_ref": False,
        })
        return True

    def action_clear_followup_po_filters(self):
        self.ensure_one()
        self.write({
            "followup_filter_po_ids": [(5, 0, 0)],
            "followup_filter_vendor_ref": False,
        })
        return True

    def action_open_so_grouped_statement(self):
        self.ensure_one()
        view = self.env.ref("account_followup_sale_order.res_partner_so_statement_form_view")
        return {
            "name": f"Estado de Cuenta Cliente (OV) - {self.display_name}",
            "type": "ir.actions.act_window",
            "res_model": "res.partner",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "current",
        }

    def action_open_po_grouped_statement(self):
        self.ensure_one()
        view = self.env.ref("account_followup_sale_order.res_partner_po_statement_form_view")
        return {
            "name": f"Estado de Cuenta Proveedor (OC) - {self.display_name}",
            "type": "ir.actions.act_window",
            "res_model": "res.partner",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "current",
        }

    def action_open_divided_from_report(self, mode="sale", so_ids=None, po_ids=None, search_text=""):
        """Llamado desde el botón de la barra superior de Estado de Cuenta para abrir
        directamente la vista dividida con los mismos filtros seleccionados."""
        self.ensure_one()
        vals = {}
        if mode == "purchase":
            if po_ids is not None:
                vals["followup_filter_po_ids"] = [(6, 0, po_ids)]
            if search_text is not None:
                vals["followup_filter_vendor_ref"] = search_text or False
            if vals:
                self.write(vals)
            return self.action_open_po_grouped_statement()
        else:
            if so_ids is not None:
                vals["followup_filter_so_id"] = False
                vals["followup_filter_so_ids"] = [(6, 0, so_ids)]
            if search_text is not None:
                vals["followup_filter_po_ref"] = search_text or False
            if vals:
                self.write(vals)
            return self.action_open_so_grouped_statement()

    def action_print_so_grouped_statement_pdf(self):
        self.ensure_one()
        return self.env.ref(
            "account_followup_sale_order.action_report_partner_so_statement"
        ).report_action(self)

    def action_print_po_grouped_statement_pdf(self):
        self.ensure_one()
        return self.env.ref(
            "account_followup_sale_order.action_report_partner_po_statement"
        ).report_action(self)

    def _get_open_followup_base_amls(self, mode="sale", include_reconciled=False):
        self.ensure_one()
        acc_type = "asset_receivable" if mode == "sale" else "liability_payable"
        domain = [
            ("partner_id", "child_of", self.commercial_partner_id.id),
            ("account_id.account_type", "=", acc_type),
            ("parent_state", "=", "posted"),
        ]
        if not include_reconciled:
            domain.append(("reconciled", "=", False))

        amls = self.env["account.move.line"].search(domain)
        if mode == "sale" and not include_reconciled:
            amls = amls.filtered(lambda l: not l._is_excluded_from_followup())
        return amls

    def _get_active_filter_so_ids(self, options=None):
        self.ensure_one()
        options = options or {}
        if options.get("filter_so_ids"):
            return list(options["filter_so_ids"])
        ids = set(self.followup_filter_so_ids.ids)
        if self.followup_filter_so_id:
            ids.add(self.followup_filter_so_id.id)
        return list(ids)

    def _get_active_filter_po_ids(self, options=None):
        self.ensure_one()
        options = options or {}
        if options.get("filter_po_ids"):
            return list(options["filter_po_ids"])
        return list(self.followup_filter_po_ids.ids)

    def _get_filtered_followup_amls(self, options=None, mode="sale"):
        self.ensure_one()
        options = options or {}
        include_rec = options.get("include_reconciled", self.followup_include_reconciled)
        amls = self._get_open_followup_base_amls(mode=mode, include_reconciled=include_rec)

        if mode == "sale":
            filter_order_ids = self._get_active_filter_so_ids(options=options)
            filter_ref = (
                options.get("filter_po_ref")
                if "filter_po_ref" in options
                else self.followup_filter_po_ref
            )
            order_model = "sale.order"
            ref_field = "followup_client_order_ref"
        else:
            filter_order_ids = self._get_active_filter_po_ids(options=options)
            filter_ref = (
                options.get("filter_vendor_ref")
                if "filter_vendor_ref" in options
                else self.followup_filter_vendor_ref
            )
            order_model = "purchase.order"
            ref_field = "followup_vendor_ref"

        if filter_order_ids:
            order_names = [
                n.lower()
                for n in self.env[order_model].browse(filter_order_ids).mapped("name")
                if n
            ]
            amls = amls.filtered(
                lambda l: l._get_effective_order(mode=mode).id in filter_order_ids
                or any(
                    n in (l.move_id.invoice_origin or "").lower()
                    or n in (l.ref or "").lower()
                    for n in order_names
                )
            )

        if filter_ref:
            tokens = [t.strip().lower() for t in filter_ref.split(",") if t.strip()]
            if tokens:
                amls = amls.filtered(
                    lambda l: any(
                        tok in (l[ref_field] or "").lower()
                        or tok in (l._get_effective_order(mode=mode).name or "").lower()
                        or tok in (l.move_id.invoice_origin or "").lower()
                        or tok in (l.ref or "").lower()
                        for tok in tokens
                    )
                )

        return amls.sorted(key=lambda l: (l.date or fields.Date.today(), l.id))

    def _get_followup_grouped_by_currency_and_so(self, options=None):
        return self._get_followup_grouped_by_currency_and_order(options=options, mode="sale")

    def _get_followup_grouped_by_currency_and_po(self, options=None):
        return self._get_followup_grouped_by_currency_and_order(options=options, mode="purchase")

    def _get_followup_grouped_by_currency_and_order(self, options=None, mode="sale"):
        """Construye la jerarquía dividida en 2 niveles:
        Nivel 1: Moneda
        Nivel 2: Orden de Venta (mode='sale') u Orden de Compra (mode='purchase'),
                 incluyendo facturas, notas de crédito y pagos por orden."""
        self.ensure_one()
        options = options or {}
        is_sale = mode == "sale"
        hide_orders = bool(options.get("hide_orders", False))
        amls = self._get_filtered_followup_amls(options=options, mode=mode)
        company_currency = self.env.company.currency_id

        # Recolectar tokens de órdenes por si hide_orders=True (para limpiar nombres en PDF)
        scrub_tokens = set()
        if hide_orders:
            for aml in amls:
                ord_rec = aml._get_effective_order(mode=mode)
                if ord_rec:
                    scrub_tokens.add(ord_rec.name)
                    ext_ref = ord_rec.client_order_ref if is_sale else ord_rec.partner_ref
                    if ext_ref:
                        scrub_tokens.add(ext_ref)
                if aml.followup_client_order_ref:
                    scrub_tokens.add(aml.followup_client_order_ref)
                if aml.followup_vendor_ref:
                    scrub_tokens.add(aml.followup_vendor_ref)

        by_currency = defaultdict(lambda: {
            "orders": defaultdict(list),
            "without_order": [],
            "unapplied_payments": [],
        })

        for aml in amls:
            currency = aml.currency_id or company_currency
            bucket = by_currency[currency]
            eff_order = aml._get_effective_order(mode=mode)

            if eff_order:
                bucket["orders"][eff_order].append(aml)
            else:
                if is_sale:
                    is_payment_or_credit = (
                        bool(aml.payment_id)
                        or aml.move_id.move_type == "out_refund"
                        or aml.amount_residual_currency < 0
                        or (not aml.currency_id and aml.amount_residual < 0)
                    )
                else:
                    is_payment_or_credit = (
                        bool(aml.payment_id)
                        or aml.move_id.move_type == "in_refund"
                        or aml.amount_residual_currency > 0
                        or (not aml.currency_id and aml.amount_residual > 0)
                    )

                if is_payment_or_credit:
                    bucket["unapplied_payments"].append(aml)
                else:
                    bucket["without_order"].append(aml)

        result = []
        today = fields.Date.context_today(self)

        for currency, data in sorted(by_currency.items(), key=lambda item: item[0].name):
            currency_total_residual = 0.0
            currency_total_overdue = 0.0
            so_blocks = []

            sorted_orders = sorted(
                data["orders"].keys(),
                key=lambda o: (o.date_order or fields.Datetime.now(), o.name),
            )

            for idx, order_rec in enumerate(sorted_orders, start=1):
                # Evitar duplicar líneas de pago si ya aparecen como partial debajo de una factura del mismo bloque
                block_amls = data["orders"][order_rec]
                shown_partial_aml_ids = set()
                pre_lines = []
                for aml in block_amls:
                    lvals = self._prepare_followup_aml_vals(
                        aml, currency, today, mode=mode, scrub_tokens=scrub_tokens
                    )
                    if not lvals["is_payment_line"]:
                        for p in lvals["applied_partials"]:
                            if p.get("aml_id"):
                                shown_partial_aml_ids.add(p["aml_id"])
                    pre_lines.append((aml, lvals))

                lines_data = []
                order_subtotal = 0.0
                for aml, line_vals in pre_lines:
                    if line_vals["is_payment_line"] and aml.id in shown_partial_aml_ids and aml.reconciled:
                        # Ya se muestra desglosado como pago aplicado debajo de su factura
                        continue
                    order_subtotal += line_vals["residual"]
                    currency_total_residual += line_vals["residual"]
                    if line_vals["is_overdue"] and line_vals["residual"] > 0:
                        currency_total_overdue += line_vals["residual"]
                    lines_data.append(line_vals)

                ext_ref = (
                    (order_rec.client_order_ref or "-")
                    if is_sale
                    else (order_rec.partner_ref or "-")
                )
                so_blocks.append({
                    "block_index": idx,
                    "so": order_rec,
                    "so_name": order_rec.name,
                    "so_date": order_rec.date_order.date() if order_rec.date_order else False,
                    "client_order_ref": ext_ref,
                    "so_amount_total": order_rec.amount_total,
                    "so_currency": order_rec.currency_id,
                    "lines": lines_data,
                    "subtotal": order_subtotal,
                })

            without_so_lines = []
            without_so_subtotal = 0.0
            for aml in data["without_order"]:
                line_vals = self._prepare_followup_aml_vals(
                    aml, currency, today, mode=mode, scrub_tokens=scrub_tokens
                )
                without_so_subtotal += line_vals["residual"]
                currency_total_residual += line_vals["residual"]
                if line_vals["is_overdue"] and line_vals["residual"] > 0:
                    currency_total_overdue += line_vals["residual"]
                without_so_lines.append(line_vals)

            unapplied_lines = []
            unapplied_subtotal = 0.0
            for aml in data["unapplied_payments"]:
                line_vals = self._prepare_followup_aml_vals(
                    aml, currency, today, mode=mode, scrub_tokens=scrub_tokens
                )
                unapplied_subtotal += line_vals["residual"]
                currency_total_residual += line_vals["residual"]
                unapplied_lines.append(line_vals)

            result.append({
                "currency": currency,
                "so_blocks": so_blocks,
                "without_so_lines": without_so_lines,
                "without_so_subtotal": without_so_subtotal,
                "unapplied_lines": unapplied_lines,
                "unapplied_subtotal": unapplied_subtotal,
                "total_overdue": currency_total_overdue,
                "total_not_due": currency_total_residual - currency_total_overdue,
                "total_residual": currency_total_residual,
            })

        return result

    def _prepare_followup_aml_vals(self, aml, currency, today, mode="sale", scrub_tokens=None):
        is_sale = mode == "sale"
        sign = 1.0 if is_sale else -1.0
        company_currency = self.env.company.currency_id

        if aml.currency_id and aml.currency_id == currency and currency != company_currency:
            original_amount = aml.amount_currency * sign
            residual_amount = aml.amount_residual_currency * sign
        else:
            original_amount = aml.balance * sign
            residual_amount = aml.amount_residual * sign

        is_payment_line = bool(
            aml.payment_id
            or getattr(aml.move_id, "origin_payment_id", False)
            or (is_sale and aml.balance < 0 and aml.move_id.move_type == "entry")
            or (not is_sale and aml.balance > 0 and aml.move_id.move_type == "entry")
        )

        due_date = aml.date_maturity or aml.date
        is_overdue = bool(due_date and due_date < today and residual_amount > 0)

        move_name = aml.move_id.name or aml.name or ""
        if is_payment_line and move_name and not move_name.lower().startswith("pago"):
            display_doc_name = f"Pago: {move_name}"
        else:
            display_doc_name = move_name

        if scrub_tokens:
            display_doc_name = scrub_order_tokens_from_text(display_doc_name, scrub_tokens)

        partials = [] if is_payment_line else aml._get_applied_partials_for_followup()
        if scrub_tokens and partials:
            for p in partials:
                p["move_name"] = scrub_order_tokens_from_text(p["move_name"], scrub_tokens)
                p["ref"] = ""

        ref_val = (
            (aml.followup_client_order_ref or aml.ref or "")
            if is_sale
            else (aml.followup_vendor_ref or aml.ref or "")
        )

        return {
            "aml": aml,
            "move_name": display_doc_name,
            "is_payment_line": is_payment_line,
            "move_type_label": dict(aml.move_id._fields["move_type"].selection).get(
                aml.move_id.move_type, ""
            ),
            "date": aml.date,
            "date_maturity": due_date,
            "ref": "" if scrub_tokens else ref_val,
            "original_amount": original_amount,
            "residual": residual_amount,
            "is_overdue": is_overdue,
            "applied_partials": partials,
        }

    @api.depends(
        "followup_filter_so_id",
        "followup_filter_so_ids",
        "followup_filter_po_ref",
        "followup_include_reconciled",
    )
    def _compute_followup_grouped_html(self):
        IrQweb = self.env["ir.qweb"]
        for partner in self:
            grouped_data = partner._get_followup_grouped_by_currency_and_order(mode="sale")
            partner.followup_grouped_html = IrQweb._render(
                "account_followup_sale_order.followup_grouped_screen_table",
                {
                    "partner": partner,
                    "currency_groups": grouped_data,
                    "order_mode": "sale",
                    "hide_orders": False,
                },
            )

    @api.depends(
        "followup_filter_po_ids",
        "followup_filter_vendor_ref",
        "followup_include_reconciled",
    )
    def _compute_followup_po_grouped_html(self):
        IrQweb = self.env["ir.qweb"]
        for partner in self:
            grouped_data = partner._get_followup_grouped_by_currency_and_order(mode="purchase")
            partner.followup_po_grouped_html = IrQweb._render(
                "account_followup_sale_order.followup_grouped_screen_table",
                {
                    "partner": partner,
                    "currency_groups": grouped_data,
                    "order_mode": "purchase",
                    "hide_orders": False,
                },
            )
