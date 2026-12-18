from collections import defaultdict
from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    followup_filter_so_id = fields.Many2one(
        comodel_name="sale.order",
        string="Filtrar por OV (Individual)",
    )
    followup_filter_so_ids = fields.Many2many(
        comodel_name="sale.order",
        relation="res_partner_followup_filter_so_rel",
        column1="partner_id",
        column2="sale_order_id",
        string="Filtrar por Órdenes de Venta",
        domain="[('id', 'in', followup_available_so_ids)]",
        help="Selecciona una o varias Órdenes de Venta con saldo pendiente.",
    )
    followup_available_so_ids = fields.Many2many(
        comodel_name="sale.order",
        compute="_compute_followup_available_so_ids",
    )
    followup_filter_po_ref = fields.Char(
        string="Folio OV / OC Cliente",
        help="Escribe uno o varios folios separados por coma (ej. S02525, PO-9988).",
    )
    followup_grouped_html = fields.Html(
        string="Estado de Cuenta Agrupado por OV",
        compute="_compute_followup_grouped_html",
        sanitize=False,
    )

    @api.depends("commercial_partner_id")
    def _compute_followup_available_so_ids(self):
        for partner in self:
            amls = partner._get_open_followup_base_amls()
            so_ids = amls.mapped("followup_sale_order_id").ids
            partner.followup_available_so_ids = [(6, 0, so_ids)]

    def _get_statement_today_str(self):
        return fields.Date.context_today(self).strftime("%Y-%m-%d")

    def _get_active_filter_so_names_str(self):
        self.ensure_one()
        ids = self._get_active_filter_so_ids()
        if not ids:
            return ""
        return ", ".join(self.env["sale.order"].browse(ids).mapped("name"))

    def action_clear_followup_so_filters(self):
        self.ensure_one()
        self.write({
            "followup_filter_so_id": False,
            "followup_filter_so_ids": [(5, 0, 0)],
            "followup_filter_po_ref": False,
        })
        return True

    def action_open_so_grouped_statement(self):
        self.ensure_one()
        view = self.env.ref("account_followup_sale_order.res_partner_so_statement_form_view")
        return {
            "name": f"Estado de Cuenta por OV - {self.display_name}",
            "type": "ir.actions.act_window",
            "res_model": "res.partner",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "current",
        }

    def action_print_so_grouped_statement_pdf(self):
        self.ensure_one()
        return self.env.ref(
            "account_followup_sale_order.action_report_partner_so_statement"
        ).report_action(self)

    def _get_open_followup_base_amls(self):
        self.ensure_one()
        if "unreconciled_aml_ids" in self._fields:
            amls = self.unreconciled_aml_ids.filtered(
                lambda l: l.parent_state == "posted"
                and not l.reconciled
                and not l._is_excluded_from_followup()
            )
        else:
            amls = self.env["account.move.line"].search([
                ("partner_id", "child_of", self.commercial_partner_id.id),
                ("account_id.account_type", "=", "asset_receivable"),
                ("reconciled", "=", False),
                ("parent_state", "=", "posted"),
            ]).filtered(lambda l: not l._is_excluded_from_followup())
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

    def _get_filtered_followup_amls(self, options=None):
        self.ensure_one()
        options = options or {}
        amls = self._get_open_followup_base_amls()

        filter_so_ids = self._get_active_filter_so_ids(options=options)
        filter_po_ref = (
            options.get("filter_po_ref")
            if "filter_po_ref" in options
            else self.followup_filter_po_ref
        )

        if filter_so_ids:
            so_names = [
                n.lower()
                for n in self.env["sale.order"].browse(filter_so_ids).mapped("name")
                if n
            ]
            amls = amls.filtered(
                lambda l: l.followup_sale_order_id.id in filter_so_ids
                or any(
                    n in (l.move_id.invoice_origin or "").lower()
                    or n in (l.ref or "").lower()
                    for n in so_names
                )
            )

        if filter_po_ref:
            tokens = [t.strip().lower() for t in filter_po_ref.split(",") if t.strip()]
            if tokens:
                amls = amls.filtered(
                    lambda l: any(
                        tok in (l.followup_client_order_ref or "").lower()
                        or tok in (l.followup_sale_order_id.name or "").lower()
                        or tok in (l.move_id.invoice_origin or "").lower()
                        or tok in (l.ref or "").lower()
                        for tok in tokens
                    )
                )

        return amls.sorted(key=lambda l: (l.date or fields.Date.today(), l.id))

    def _get_followup_grouped_by_currency_and_so(self, options=None):
        self.ensure_one()
        amls = self._get_filtered_followup_amls(options=options)
        company_currency = self.env.company.currency_id

        by_currency = defaultdict(lambda: {
            "sale_orders": defaultdict(list),
            "without_so": [],
            "unapplied_payments": [],
        })

        for aml in amls:
            currency = aml.currency_id or company_currency
            bucket = by_currency[currency]

            if aml.followup_sale_order_id:
                bucket["sale_orders"][aml.followup_sale_order_id].append(aml)
            else:
                is_payment_or_credit = (
                    bool(aml.payment_id)
                    or aml.move_id.move_type in ("in_invoice", "out_refund")
                    or aml.amount_residual_currency < 0
                    or (not aml.currency_id and aml.amount_residual < 0)
                )
                if is_payment_or_credit:
                    bucket["unapplied_payments"].append(aml)
                else:
                    bucket["without_so"].append(aml)

        result = []
        today = fields.Date.context_today(self)

        for currency, data in sorted(by_currency.items(), key=lambda item: item[0].name):
            currency_total_residual = 0.0
            currency_total_overdue = 0.0
            so_blocks = []

            sorted_sos = sorted(
                data["sale_orders"].keys(),
                key=lambda s: (s.date_order or fields.Datetime.now(), s.name),
            )

            for so in sorted_sos:
                lines_data = []
                so_subtotal = 0.0
                for aml in data["sale_orders"][so]:
                    line_vals = self._prepare_followup_aml_vals(aml, currency, today)
                    so_subtotal += line_vals["residual"]
                    currency_total_residual += line_vals["residual"]
                    if line_vals["is_overdue"] and line_vals["residual"] > 0:
                        currency_total_overdue += line_vals["residual"]
                    lines_data.append(line_vals)

                so_blocks.append({
                    "so": so,
                    "so_name": so.name,
                    "so_date": so.date_order.date() if so.date_order else False,
                    "client_order_ref": so.client_order_ref or "-",
                    "so_amount_total": so.amount_total,
                    "so_currency": so.currency_id,
                    "lines": lines_data,
                    "subtotal": so_subtotal,
                })

            without_so_lines = []
            without_so_subtotal = 0.0
            for aml in data["without_so"]:
                line_vals = self._prepare_followup_aml_vals(aml, currency, today)
                without_so_subtotal += line_vals["residual"]
                currency_total_residual += line_vals["residual"]
                if line_vals["is_overdue"] and line_vals["residual"] > 0:
                    currency_total_overdue += line_vals["residual"]
                without_so_lines.append(line_vals)

            unapplied_lines = []
            unapplied_subtotal = 0.0
            for aml in data["unapplied_payments"]:
                line_vals = self._prepare_followup_aml_vals(aml, currency, today)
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

    def _prepare_followup_aml_vals(self, aml, currency, today):
        company_currency = self.env.company.currency_id
        if aml.currency_id and aml.currency_id == currency and currency != company_currency:
            original_amount = aml.amount_currency
            residual_amount = aml.amount_residual_currency
        else:
            original_amount = aml.balance
            residual_amount = aml.amount_residual

        due_date = aml.date_maturity or aml.date
        is_overdue = bool(due_date and due_date < today and residual_amount > 0)

        return {
            "aml": aml,
            "move_name": aml.move_id.name or aml.name,
            "move_type_label": dict(aml.move_id._fields["move_type"].selection).get(
                aml.move_id.move_type, ""
            ),
            "date": aml.date,
            "date_maturity": due_date,
            "ref": aml.followup_client_order_ref or aml.ref or "",
            "original_amount": original_amount,
            "residual": residual_amount,
            "is_overdue": is_overdue,
            "applied_partials": aml._get_applied_partials_for_followup(),
        }

    @api.depends(
        "followup_filter_so_id",
        "followup_filter_so_ids",
        "followup_filter_po_ref",
    )
    def _compute_followup_grouped_html(self):
        IrQweb = self.env["ir.qweb"]
        for partner in self:
            grouped_data = partner._get_followup_grouped_by_currency_and_so()
            partner.followup_grouped_html = IrQweb._render(
                "account_followup_sale_order.followup_grouped_screen_table",
                {
                    "partner": partner,
                    "currency_groups": grouped_data,
                },
            )
