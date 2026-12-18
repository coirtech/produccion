from odoo import fields, models
from .account_move_line import scrub_order_tokens_from_text

try:
    from odoo.fields import Domain
except ImportError:
    Domain = None


class AccountReport(models.Model):
    _inherit = "account.report"

    filter_sale_order = fields.Boolean(
        string="Filtrar por Orden de Venta / Orden de Compra",
        default=False,
    )

    def _is_sale_order_filter_active(self):
        self.ensure_one()
        return bool(
            self.filter_sale_order
            or (self.root_report_id and self.root_report_id.filter_sale_order)
            or self.filter_partner
        )

    def _detect_order_filter_mode(self, options):
        """Detecta dinámicamente si el reporte actual muestra Clientes ('sale'),
        Proveedores ('purchase') o ambos ('both')."""
        account_types = options.get("account_type") or []
        selected_ids = [
            str(at.get("id", ""))
            for at in account_types
            if at.get("selected")
        ]
        if not selected_ids and account_types:
            # En Odoo account_reports, si ninguno tiene selected=True significa "Todos seleccionados"
            selected_ids = [str(at.get("id", "")) for at in account_types]

        has_receivable = any("receivable" in aid for aid in selected_ids)
        has_payable = any("payable" in aid for aid in selected_ids)

        if has_receivable and not has_payable:
            return "sale"
        if has_payable and not has_receivable:
            return "purchase"
        return "both"

    def _init_options_sale_order(self, options, previous_options=None):
        if not self._is_sale_order_filter_active():
            return

        previous_options = previous_options or {}
        options["filter_sale_order"] = True
        options["order_filter_mode"] = self._detect_order_filter_mode(options)

        only_open = previous_options.get("only_open_sale_orders", True)
        options["only_open_sale_orders"] = bool(only_open)

        # Interruptor para mostrar/ocultar órdenes en el PDF (desactivado por defecto)
        options["show_orders_in_pdf"] = bool(previous_options.get("show_orders_in_pdf", False))

        # 1. Órdenes de Venta seleccionadas (Clientes)
        raw_so_ids = previous_options.get("sale_order_ids") or []
        clean_so_ids = [int(so_id) for so_id in raw_so_ids if str(so_id).isdigit()]
        selected_sos = (
            self.env["sale.order"].search([("id", "in", clean_so_ids)])
            if clean_so_ids
            else self.env["sale.order"]
        )
        options["sale_order_ids"] = selected_sos.ids
        options["selected_sale_order_names"] = selected_sos.mapped("name")

        # 2. Órdenes de Compra seleccionadas (Proveedores)
        raw_po_ids = previous_options.get("purchase_order_ids") or []
        clean_po_ids = [int(po_id) for po_id in raw_po_ids if str(po_id).isdigit()]
        selected_pos = (
            self.env["purchase.order"].search([("id", "in", clean_po_ids)])
            if clean_po_ids
            else self.env["purchase.order"]
        )
        options["purchase_order_ids"] = selected_pos.ids
        options["selected_purchase_order_names"] = selected_pos.mapped("name")

        # 3. Búsqueda rápida por texto (OV / OC / Referencia)
        options["so_po_search"] = (previous_options.get("so_po_search") or "").strip()

        # 4. Dominios inteligentes para los selectores desplegables
        options["sale_order_selector_domain"] = self._compute_order_selector_domain(
            options, mode="sale"
        )
        options["purchase_order_selector_domain"] = self._compute_order_selector_domain(
            options, mode="purchase"
        )

    def _compute_order_selector_domain(self, options, mode="sale"):
        is_sale = mode == "sale"
        acc_type = "asset_receivable" if is_sale else "liability_payable"
        order_field = "followup_sale_order_id" if is_sale else "followup_purchase_order_id"
        selected_key = "sale_order_ids" if is_sale else "purchase_order_ids"

        aml_domain = [
            ("parent_state", "=", "posted"),
            ("account_id.account_type", "=", acc_type),
            (order_field, "!=", False),
        ]
        partner_ids = [
            int(pid) for pid in (options.get("partner_ids") or []) if str(pid).isdigit()
        ]
        commercial_ids = []
        if partner_ids:
            partners = self.env["res.partner"].browse(partner_ids)
            commercial_ids = partners.mapped("commercial_partner_id").ids or partner_ids
            aml_domain.append(("partner_id", "child_of", commercial_ids))

        if options.get("only_open_sale_orders", True):
            aml_domain.append(("reconciled", "=", False))
            grouped = self.env["account.move.line"]._read_group(
                aml_domain,
                groupby=[order_field],
            )
            order_ids = [row[0].id for row in grouped if row and row[0]]
            selected_ids = options.get(selected_key) or []
            all_ids = list(set(order_ids + selected_ids))
            return [["id", "in", all_ids]]

        if commercial_ids:
            grouped = self.env["account.move.line"]._read_group(
                aml_domain,
                groupby=[order_field],
            )
            aml_order_ids = [row[0].id for row in grouped if row and row[0]]
            if is_sale:
                return [
                    "|",
                    "|",
                    ["partner_id", "child_of", commercial_ids],
                    ["partner_invoice_id", "child_of", commercial_ids],
                    ["id", "in", aml_order_ids],
                ]
            return [
                "|",
                ["partner_id", "child_of", commercial_ids],
                ["id", "in", aml_order_ids],
            ]

        return []

    def _expand_amls_with_reconciled_payments(self, base_aml_domain):
        """Dado el dominio de facturas/apuntes que coinciden con las OV/OC filtradas,
        expande el conjunto de IDs para incluir TODOS los pagos (totales o parciales)
        conciliados con esas facturas, además de los plazos del mismo asiento."""
        Aml = self.env["account.move.line"].sudo()
        Partial = self.env["account.partial.reconcile"].sudo()

        seed_amls = Aml.search(
            [
                ("parent_state", "=", "posted"),
                ("account_id.account_type", "in", ("asset_receivable", "liability_payable")),
            ]
            + base_aml_domain
        )
        if not seed_amls:
            return [0]

        # Incluir todas las líneas CxC/CxP de las mismas facturas (ej. plazos #1, #2)
        invoice_moves = seed_amls.filtered(lambda l: not l.payment_id).mapped("move_id")
        all_ids = set(seed_amls.ids)
        if invoice_moves:
            sibling_amls = Aml.search([
                ("move_id", "in", invoice_moves.ids),
                ("account_id.account_type", "in", ("asset_receivable", "liability_payable")),
            ])
            all_ids.update(sibling_amls.ids)

        # Rastrear pagos y notas de crédito conciliados con esos apuntes
        partials = Partial.search([
            "|",
            ("debit_move_id", "in", list(all_ids)),
            ("credit_move_id", "in", list(all_ids)),
        ])
        if partials:
            all_ids.update(partials.mapped("debit_move_id").ids)
            all_ids.update(partials.mapped("credit_move_id").ids)

        return list(all_ids)

    def _get_options_sale_order_domain(self, options):
        if not options.get("filter_sale_order"):
            return []

        or_branches = []

        # 1. Filtro por Órdenes de Venta (Clientes)
        so_ids = options.get("sale_order_ids") or []
        if so_ids:
            selected_sos = self.env["sale.order"].sudo().browse(so_ids)
            so_names = [n for n in selected_sos.mapped("name") if n]
            terms = [("followup_sale_order_id", "in", so_ids)]
            for name in so_names:
                terms.append(("move_id.invoice_origin", "ilike", name))
                terms.append(("ref", "ilike", name))
            or_branches.append(["|"] * (len(terms) - 1) + terms)

        # 2. Filtro por Órdenes de Compra (Proveedores)
        po_ids = options.get("purchase_order_ids") or []
        if po_ids:
            selected_pos = self.env["purchase.order"].sudo().browse(po_ids)
            po_names = [n for n in selected_pos.mapped("name") if n]
            terms = [("followup_purchase_order_id", "in", po_ids)]
            for name in po_names:
                terms.append(("move_id.invoice_origin", "ilike", name))
                terms.append(("ref", "ilike", name))
            or_branches.append(["|"] * (len(terms) - 1) + terms)

        # Mostrar OV y/u OC seleccionadas (unión si el usuario eligió ambas en Libro Mayor)
        subdomains = []
        if len(or_branches) == 1:
            subdomains.append(or_branches[0])
        elif len(or_branches) == 2:
            subdomains.append(["|"] + or_branches[0] + or_branches[1])

        # 3. Filtro rápido por texto (OV, OC o referencia)
        search_text = (options.get("so_po_search") or "").strip()
        if search_text:
            tokens = [t.strip() for t in search_text.split(",") if t.strip()]
            token_domains = []
            for tok in tokens:
                token_domains.append([
                    "|",
                    "|",
                    "|",
                    "|",
                    "|",
                    ("followup_sale_order_id.name", "ilike", tok),
                    ("followup_client_order_ref", "ilike", tok),
                    ("followup_purchase_order_id.name", "ilike", tok),
                    ("followup_vendor_ref", "ilike", tok),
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

        base_domain = subdomains[0] if len(subdomains) == 1 else (["&"] + subdomains[0] + subdomains[1])
        expanded_aml_ids = self._expand_amls_with_reconciled_payments(base_domain)
        return [("id", "in", expanded_aml_ids)]

    def _get_options_domain(self, options, date_scope):
        domain = super()._get_options_domain(options, date_scope)
        extra_domain = self._get_options_sale_order_domain(options)
        if not extra_domain:
            return domain
        if Domain is not None and isinstance(domain, Domain):
            return domain & Domain(extra_domain)
        return list(domain) + extra_domain

    def _collect_order_tokens_for_pdf_scrub(self, options):
        """Obtiene todos los folios de OV y OC relacionados con los contactos del reporte
        para ocultarlos en las líneas de facturas y pagos al exportar a PDF."""
        Aml = self.env["account.move.line"].sudo()
        dom = [
            ("parent_state", "=", "posted"),
            ("account_id.account_type", "in", ("asset_receivable", "liability_payable")),
        ]
        partner_ids = [
            int(pid) for pid in (options.get("partner_ids") or []) if str(pid).isdigit()
        ]
        if partner_ids:
            partners = self.env["res.partner"].sudo().browse(partner_ids)
            comm_ids = partners.mapped("commercial_partner_id").ids or partner_ids
            dom.append(("partner_id", "child_of", comm_ids))

        tokens = set()
        for row in Aml._read_group(dom + [("followup_sale_order_id", "!=", False)], groupby=["followup_sale_order_id"]):
            if row and row[0]:
                tokens.add(row[0].name)
                if row[0].client_order_ref:
                    tokens.add(row[0].client_order_ref)

        for row in Aml._read_group(dom + [("followup_purchase_order_id", "!=", False)], groupby=["followup_purchase_order_id"]):
            if row and row[0]:
                tokens.add(row[0].name)
                if row[0].partner_ref:
                    tokens.add(row[0].partner_ref)

        return tokens

    def _get_lines(self, options, *args, **kwargs):
        lines = super()._get_lines(options, *args, **kwargs)
        is_pdf_export = (
            options.get("export_mode") == "print"
            or self.env.context.get("print_mode")
        )
        if (
            is_pdf_export
            and options.get("filter_sale_order")
            and not options.get("show_orders_in_pdf", False)
            and lines
        ):
            tokens = self._collect_order_tokens_for_pdf_scrub(options)
            if tokens:
                for line in lines:
                    if line.get("name") and isinstance(line["name"], str):
                        line["name"] = scrub_order_tokens_from_text(line["name"], tokens)
                    for col in line.get("columns") or []:
                        expr_label = col.get("expression_label", "")
                        if expr_label in ("communication", "ref", "name", "invoice_origin"):
                            for key in ("name", "no_format"):
                                if isinstance(col.get(key), str):
                                    col[key] = scrub_order_tokens_from_text(col[key], tokens)
        return lines
