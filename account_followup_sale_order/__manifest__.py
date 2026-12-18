{
    "name": "Seguimiento y Estado de Cuenta por OV y OC - Clientes y Proveedores (v6)",
    "version": "19.0.1.0.6",
    "category": "Accounting/Accounting",
    "summary": "Filtra y divide Estados de Cuenta de Clientes (OV) y Proveedores (OC), incluye pagos por orden e interruptor para ocultar órdenes en PDF.",
    "author": "Custom Development",
    "license": "OEEL-1",
    "depends": [
        "sale_management",
        "purchase",
        "account",
        "account_reports",
        "account_followup",
    ],
    "data": [
        "security/ir.model.access.csv",
        "wizard/followup_so_filter_wizard_views.xml",
        "views/account_payment_views.xml",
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
