from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    allow_negative_stock = fields.Boolean(
        string="Allow Negative Stock",
        help="If this option is not active on this product nor on its "
        "product category and that this product is a storable product, "
        "then the validation of the related stock moves will be blocked if "
        "the stock level becomes negative with the stock move.",
    )
