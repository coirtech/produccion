{
    'name': 'Recepción de Materia Prima en Andén',
    'version': '19.0.5.7.0',
    'category': 'Inventory/Purchase',
    'summary': 'Escaneo con PIN, ubicación destino desde Tipo de Operación Recepciones, interruptor PDF transportista y filtro OC cerradas',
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
