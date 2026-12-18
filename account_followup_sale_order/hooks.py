import logging
from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def _get_env(args):
    if len(args) == 1 and hasattr(args[0], "cr"):
        return args[0]
    return api.Environment(args[0], SUPERUSER_ID, {})


def setup_sale_order_report_filter_and_backfill(env):
    # 1. Activar filtro en reportes de contactos / estado de cuenta cliente y proveedor / CxC y CxP
    AccountReport = env["account.report"].sudo()
    target_reports = AccountReport.search([
        "|",
        ("filter_partner", "=", True),
        ("filter_account_type", "!=", False),
    ])
    if target_reports:
        target_reports.write({"filter_sale_order": True})

    # 2. Exponer casilla filter_sale_order en la configuración de account.report
    IrUiView = env["ir.ui.view"].sudo()
    report_form = env.ref("account_reports.account_report_form", raise_if_not_found=False)
    existing_rep_inh = IrUiView.search([
        ("name", "=", "account.report.form.dynamic.inherit.so"),
        ("model", "=", "account.report"),
    ], limit=1)
    if report_form and not existing_rep_inh:
        arch = """<?xml version="1.0"?>
<data>
    <xpath expr="//field[@name='filter_partner']" position="after">
        <field name="filter_sale_order"/>
    </xpath>
</data>"""
        try:
            with env.cr.savepoint():
                IrUiView.create({
                    "name": "account.report.form.dynamic.inherit.so",
                    "model": "account.report",
                    "type": "form",
                    "inherit_id": report_form.id,
                    "priority": 99,
                    "arch_base": arch,
                    "active": True,
                })
        except Exception as exc:
            _logger.warning("account_followup_sale_order: Vista config account.report omitida (%s)", exc)

    # 3. Recalcular OV y OC en apuntes por cobrar y por pagar existentes
    amls = env["account.move.line"].sudo().search([
        ("account_id.account_type", "in", ("asset_receivable", "liability_payable")),
        "|",
        ("followup_sale_order_id", "=", False),
        ("followup_purchase_order_id", "=", False),
    ])
    if amls:
        amls._compute_followup_sale_info()


def post_init_hook(*args):
    env = _get_env(args)
    setup_sale_order_report_filter_and_backfill(env)


def uninstall_hook(*args):
    env = _get_env(args)
    IrUiView = env["ir.ui.view"].sudo()
    dyn_views = IrUiView.with_context(active_test=False).search([
        ("name", "in", [
            "account.report.form.dynamic.inherit.so",
            "res.partner.followup.form.dynamic.inherit.so",
            "account_followup.qweb.dynamic.inherit.so",
        ])
    ])
    if dyn_views:
        dyn_views.unlink()
