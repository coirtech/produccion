from odoo import models


class AccountFollowupReport(models.AbstractModel):
    _inherit = "account.followup.report"

    def _get_followup_report_options(self, partner, options=None):
        res = super()._get_followup_report_options(partner, options=options)
        if isinstance(res, dict):
            res["filter_so_ids"] = partner._get_active_filter_so_ids()
            res["filter_po_ref"] = partner.followup_filter_po_ref or False
            res["hide_orders"] = not partner.followup_show_orders_in_pdf
        return res
