from odoo import api, fields, models


class FollowupSoFilterWizard(models.TransientModel):
    _name = "followup.so.filter.wizard"
    _description = "Filtro rápido de Seguimiento por OV / OC"

    partner_id = fields.Many2one("res.partner", string="Cliente", required=True)
    sale_order_id = fields.Many2one(
        "sale.order",
        string="Orden de Venta",
        domain="[('id', 'in', available_so_ids)]",
    )
    available_so_ids = fields.Many2many(
        "sale.order",
        compute="_compute_available_so_ids",
    )
    client_order_ref = fields.Char(string="Orden de Compra (OC Cliente)")

    @api.depends("partner_id")
    def _compute_available_so_ids(self):
        for wiz in self:
            amls = wiz.partner_id._get_open_followup_base_amls()
            so_ids = amls.mapped("followup_sale_order_id").ids
            wiz.available_so_ids = [(6, 0, so_ids)]

    @api.onchange("sale_order_id")
    def _onchange_so_fill_po(self):
        if self.sale_order_id and self.sale_order_id.client_order_ref and not self.client_order_ref:
            self.client_order_ref = self.sale_order_id.client_order_ref

    def action_apply_filter(self):
        self.ensure_one()
        self.partner_id.write({
            "followup_filter_so_id": self.sale_order_id.id,
            "followup_filter_po_ref": self.client_order_ref or False,
        })
        return {"type": "ir.actions.act_window_close"}
