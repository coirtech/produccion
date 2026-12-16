{
    'name': 'Recepción de Materia Prima en Andén',
    'version': '19.0.6.4.0',
    'category': 'Inventory/Purchase',
    'summary': 'Escaneo con PIN, filtro proveedor, solo Total OC, Maduración de selección única (8, 10 u 11 meses), Patio y Nota de recepción de Materiales',
    'depends': ['purchase', 'stock', 'barcodes', 'hr'],
    'data': [
        'security/ir.model.access.csv',
        'views/public_scanner_template.xml',
        'views/truck_reception_views.xml',
        'views/stock_picking_views.xml',
        'report/report_deliveryslip_inherit.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
