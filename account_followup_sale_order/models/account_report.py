from odoo import fields, models

try:
    from odoo.fields import Domain
except ImportError:
    Domain = None


class AccountReport(models.Model):
    _inherit = "account.report"

    filter_sale_order = fields.Boolean(
        string="Filtrar por Orden de Venta / OC",
        default=False,
    )

    def _is_sale_order_filter_active(self):
        self.ensure_one()
        return bool(
            self.filter_sale_order
            or (self.root_report_id and self.root_report_id.filter_sale_order)
            or self.filter_partner
        )

    def _init_options_sale_order(self, options, previous_options=None):
        if not self._is_sale_order_filter_active():
            return

        previous_options = previous_options or {}
        options["filter_sale_order"] = True

        only_open = previous_options.get("only_open_sale_orders", True)
        options["only_open_sale_orders"] = bool(only_open)

        raw_so_ids = previous_options.get("sale_order_ids") or []
        clean_so_ids = [int(so_id) for so_id in raw_so_ids if str(so_id).isdigit()]
        selected_sos = (
            self.env["sale.order"].search([("id", "in", clean_so_ids)])
            if clean_so_ids
            else self.env["sale.order"]
        )
        options["sale_order_ids"] = selected_sos.ids
        options["selected_sale_order_names"] = selected_sos.mapped("name")

        options["so_po_search"] = (previous_options.get("so_po_search") or "").strip()
        options["sale_order_selector_domain"] = self._compute_sale_order_selector_domain(
            options
        )

    def _compute_sale_order_selector_domain(self, options):
        aml_domain = [
            ("parent_state", "=", "posted"),
            ("account_id.account_type", "=", "asset_receivable"),
            ("followup_sale_order_id", "!=", False),
        ]
        partner_ids = [
            int(pid) for pid in (options.get("partner_ids") or []) if str(pid).isdigit()
        ]
        if partner_ids:
            partners = self.env["res.partner"].browse(partner_ids)
            commercial_ids = partners.mapped("commercial_partner_id").ids or partner_ids
            aml_domain.append(("partner_id", "child_of", commercial_ids))

        if options.get("only_open_sale_orders", True):
            aml_domain.append(("reconciled", "=", False))
            grouped = self.env["account.move.line"]._read_group(
                aml_domain,
                groupby=["followup_sale_order_id"],
            )
            so_ids = [row[0].id for row in grouped if row and row[0]]
            selected_ids = options.get("sale_order_ids") or []
            all_ids = list(set(so_ids + selected_ids))
            return [["id", "in", all_ids]]

        if partner_ids:
            partners = self.env["res.partner"].browse(partner_ids)
            commercial_ids = partners.mapped("commercial_partner_id").ids or partner_ids
            grouped = self.env["account.move.line"]._read_group(
                aml_domain,
                groupby=["followup_sale_order_id"],
            )
            aml_so_ids = [row[0].id for row in grouped if row and row[0]]
            return [
                "|",
                "|",
                ["partner_id", "child_of", commercial_ids],
                ["partner_invoice_id", "child_of", commercial_ids],
                ["id", "in", aml_so_ids],
            ]

        return []

    def _get_options_sale_order_domain(self, options):
        if not options.get("filter_sale_order"):
            return []

        subdomains = []
        so_ids = options.get("sale_order_ids") or []
        if so_ids:
            selected_sos = self.env["sale.order"].browse(so_ids)
            so_names = [n for n in selected_sos.mapped("name") if n]
            if so_names:
                or_terms = [("followup_sale_order_id", "in", so_ids)]
                for name in so_names:
                    or_terms.append(("move_id.invoice_origin", "ilike", name))
                    or_terms.append(("ref", "ilike", name))
                prefix = ["|"] * (len(or_terms) - 1)
                subdomains.append(prefix + or_terms)
            else:
                subdomains.append([("followup_sale_order_id", "in", so_ids)])

        search_text = (options.get("so_po_search") or "").strip()
        if search_text:
            tokens = [t.strip() for t in search_text.split(",") if t.strip()]
            token_domains = []
            for tok in tokens:
                token_domains.append([
                    "|",
                    "|",
                    "|",
                    ("followup_sale_order_id.name", "ilike", tok),
                    ("followup_client_order_ref", "ilike", tok),
                    ("move_id.invoice_origin", "ilike", tok),
                    ("ref", "ilike", tok),
                ])
            if len(token_domains) == 1:
                subdomains.append(token_domains[0])
            elif len(token_domains) > 1:
                combined = ["|"] * (len(token_domains) - 1)
                for td in token_domains:
                    combined.extend(td)
                subdomains.append(combined)

        if not subdomains:
            return []
        if len(subdomains) == 1:
            return subdomains[0]
        return ["&"] + subdomains[0] + subdomains[1]

    def _get_options_domain(self, options, date_scope):
        domain = super()._get_options_domain(options, date_scope)
        extra_domain = self._get_options_sale_order_domain(options)
        if not extra_domain:
            return domain
        if Domain is not None and isinstance(domain, Domain):
            return domain & Domain(extra_domain)
        return list(domain) + extra_domain
