{
    'name': 'Recepción de Materia Prima en Andén',
    'version': '19.0.5.2.0',
    'category': 'Inventory/Purchase',
    'summary': 'Escaneo público con PIN, cambio limpio de almacén, datos de transporte obligatorios, reporte PDF y chatter ordenado',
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
