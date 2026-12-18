from odoo import api, SUPERUSER_ID
from odoo.addons.account_followup_sale_order.hooks import (
    setup_sale_order_report_filter_and_backfill,
)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    setup_sale_order_report_filter_and_backfill(env)
