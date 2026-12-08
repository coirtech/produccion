from odoo import _, api, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare


class StockQuant(models.Model):
    _inherit = "stock.quant"

    @api.constrains("product_id", "quantity")
    def check_negative_qty(self):
        p = self.env["decimal.precision"].precision_get("Product Unit of Measure")
        for quant in self:
            is_storable = getattr(
                quant.product_id, "is_storable", quant.product_id.type == "product"
            )
            if not is_storable or quant.location_id.usage not in ["internal", "transit"]:
                continue

            disallowed_by_product = (
                not quant.product_id.allow_negative_stock
                and not quant.product_id.categ_id.allow_negative_stock
            )
            disallowed_by_location = not quant.location_id.allow_negative_stock

            if not (disallowed_by_product and disallowed_by_location):
                continue

            uom = quant.product_id.uom_id
            if hasattr(uom, "compare"):
                is_negative = uom.compare(quant.quantity, 0.0) < 0
            elif getattr(uom, "rounding", 0.0):
                is_negative = (
                    float_compare(quant.quantity, 0.0, precision_rounding=uom.rounding) == -1
                )
            else:
                is_negative = (
                    float_compare(quant.quantity, 0.0, precision_digits=p) == -1
                )

            if is_negative:
                msg_add = ""
                if quant.lot_id:
                    msg_add = _(" lot '%s'") % quant.lot_id.name
                raise ValidationError(
                    _(
                        "You cannot validate this stock operation because the "
                        "stock level of the product '%(name)s'%(name_lot)s would "
                        "become negative (%(q_quantity)s) on the stock location "
                        "'%(complete_name)s' and negative stock is not allowed for "
                        "this product and/or location."
                    )
                    % {
                        "name": quant.product_id.display_name,
                        "name_lot": msg_add,
                        "q_quantity": quant.quantity,
                        "complete_name": quant.location_id.complete_name,
                    }
                )
