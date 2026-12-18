from odoo import models


class AccountFollowupReport(models.AbstractModel):
    _inherit = "account.followup.report"

    def _get_followup_report_options(self, partner, options=None):
        res = super()._get_followup_report_options(partner, options=options)
        if isinstance(res, dict):
            res["filter_so_id"] = partner.followup_filter_so_id.id
            res["filter_po_ref"] = partner.followup_filter_po_ref or False
        return res
