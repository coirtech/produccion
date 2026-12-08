{
    "name": "Stock Disallow Negative",
    "version": "19.0.1.0.0",
    "category": "Inventory/Inventory",
    "summary": "Impide que el inventario quede en negativo por defecto",
    "author": "OCA, Odoo Community Association (Adaptado para Odoo 19)",
    "website": "https://github.com/OCA/stock-logistics-warehouse",
    "license": "LGPL-3",
    "depends": ["stock"],
    "data": [
        "views/product_views.xml",
        "views/stock_location_views.xml",
    ],
    "installable": True,
    "application": False,
}
