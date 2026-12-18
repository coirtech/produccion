{
    "name": "Seguimiento de Clientes por Orden de Venta y OC (v4)",
    "version": "19.0.1.0.4",
    "category": "Accounting/Accounting",
    "summary": "Agrupa el estado de cuenta de seguimiento por Moneda y Orden de Venta, y filtra por OC del cliente.",
    "author": "Custom Development",
    "license": "OEEL-1",
    "depends": [
        "sale_management",
        "account",
        "account_followup",
    ],
    "data": [
        "security/ir.model.access.csv",
        "wizard/followup_so_filter_wizard_views.xml",
        "views/res_partner_followup_views.xml",
        "views/report_followup_templates.xml",
    ],
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": False,
}
