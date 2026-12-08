from odoo import fields, models


class ProductCategory(models.Model):
    _inherit = "product.category"

    allow_negative_stock = fields.Boolean(
        string="Allow Negative Stock",
        help="Allow negative stock levels for the storable products "
        "attached to this category. This option does not apply to products "
        "attached to sub-categories of this category.",
    )
