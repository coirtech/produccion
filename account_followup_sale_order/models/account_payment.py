from odoo import api, fields, models


class AccountPayment(models.Model):
    _inherit = "account.payment"

    followup_commercial_partner_id = fields.Many2one(
        comodel_name="res.partner",
        related="partner_id.commercial_partner_id",
        string="Contacto Comercial",
    )
    followup_sale_order_id = fields.Many2one(
        comodel_name="sale.order",
        string="Orden de Venta asociada",
        index=True,
        help="Opcional: vincula este pago o anticipo directamente a una Orden de Venta.",
    )
    followup_purchase_order_id = fields.Many2one(
        comodel_name="purchase.order",
        string="Orden de Compra asociada",
        index=True,
        help="Opcional: vincula este pago o anticipo directamente a una Orden de Compra.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        payments = super().create(vals_list)
        amls = payments.mapped("move_id.line_ids")
        if amls:
            amls._compute_followup_sale_info()
        return payments

    def write(self, vals):
        res = super().write(vals)
        if "followup_sale_order_id" in vals or "followup_purchase_order_id" in vals:
            amls = self.mapped("move_id.line_ids")
            if amls:
                amls._compute_followup_sale_info()
        return res
