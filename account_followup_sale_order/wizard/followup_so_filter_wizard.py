from odoo import api, fields, models


class FollowupSoFilterWizard(models.TransientModel):
    _name = "followup.so.filter.wizard"
    _description = "Filtro rápido de Estado de Cuenta por OV / OC"

    partner_id = fields.Many2one("res.partner", string="Contacto", required=True)
    order_mode = fields.Selection(
        selection=[("sale", "Cliente (OV)"), ("purchase", "Proveedor (OC)")],
        string="Tipo de Estado de Cuenta",
        default="sale",
        required=True,
    )
    sale_order_ids = fields.Many2many(
        "sale.order",
        string="Órdenes de Venta",
        domain="[('id', 'in', available_so_ids)]",
    )
    available_so_ids = fields.Many2many(
        "sale.order",
        compute="_compute_available_orders",
    )
    client_order_ref = fields.Char(string="Folio OV / OC Cliente")

    purchase_order_ids = fields.Many2many(
        "purchase.order",
        string="Órdenes de Compra",
        domain="[('id', 'in', available_po_ids)]",
    )
    available_po_ids = fields.Many2many(
        "purchase.order",
        compute="_compute_available_orders",
    )
    vendor_ref = fields.Char(string="Folio OC / Ref. Proveedor")

    show_orders_in_pdf = fields.Boolean(
        string="Mostrar órdenes en PDF",
        default=False,
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        partner_id = res.get("partner_id") or self.env.context.get("default_partner_id")
        if partner_id:
            partner = self.env["res.partner"].browse(partner_id)
            res["show_orders_in_pdf"] = partner.followup_show_orders_in_pdf
            if res.get("order_mode") == "purchase":
                res["purchase_order_ids"] = [(6, 0, partner.followup_filter_po_ids.ids)]
                res["vendor_ref"] = partner.followup_filter_vendor_ref
            else:
                res["sale_order_ids"] = [(6, 0, partner.followup_filter_so_ids.ids)]
                res["client_order_ref"] = partner.followup_filter_po_ref
        return res

    @api.depends("partner_id")
    def _compute_available_orders(self):
        for wiz in self:
            wiz.available_so_ids = [(6, 0, wiz.partner_id.followup_available_so_ids.ids)]
            wiz.available_po_ids = [(6, 0, wiz.partner_id.followup_available_po_ids.ids)]

    def action_apply_filter(self):
        self.ensure_one()
        vals = {"followup_show_orders_in_pdf": self.show_orders_in_pdf}
        if self.order_mode == "purchase":
            vals.update({
                "followup_filter_po_ids": [(6, 0, self.purchase_order_ids.ids)],
                "followup_filter_vendor_ref": self.vendor_ref or False,
            })
        else:
            vals.update({
                "followup_filter_so_id": False,
                "followup_filter_so_ids": [(6, 0, self.sale_order_ids.ids)],
                "followup_filter_po_ref": self.client_order_ref or False,
            })
        self.partner_id.write(vals)
        return {"type": "ir.actions.act_window_close"}
