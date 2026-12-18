{
    "name": "Seguimiento y Estado de Cuenta por Orden de Venta y OC (v5)",
    "version": "19.0.1.0.5",
    "category": "Accounting/Accounting",
    "summary": "Filtra el Estado de cuenta del cliente por una o varias OV/OC en la barra superior y agrupa saldos por OV.",
    "author": "Custom Development",
    "license": "OEEL-1",
    "depends": [
        "sale_management",
        "account",
        "account_reports",
        "account_followup",
    ],
    "data": [
        "security/ir.model.access.csv",
        "wizard/followup_so_filter_wizard_views.xml",
        "views/res_partner_followup_views.xml",
        "views/report_followup_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "account_followup_sale_order/static/src/components/sale_order_filter/filters.js",
            "account_followup_sale_order/static/src/components/sale_order_filter/filters.xml",
        ],
    },
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": False,
}
