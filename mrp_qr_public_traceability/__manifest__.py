{
    'name': 'MRP QR Public Traceability',
    'version': '19.0.1.2.6',
    'category': 'Manufacturing/Manufacturing',
    'summary': 'QR con URL pública de trazabilidad y división de lotes por entregas (Empresa, Cliente, Piezas, OF, OT, Empleado e Insumos)',
    'description': '''
        Módulo para Odoo 19 (Odoo.sh) que consolida la genealogía inversa de un lote fabricado y permite dividirlo en múltiples entregas:
        - Asistente al generar el QR para imprimir el lote completo o dividirlo en N sub-lotes / entregas (ej. 3,000 en 2,000 y 1,000, o en 3+ entregas sucesivas).
        - Cada sub-lote conserva su propio QR permanente y su cantidad fija de piezas sin alterar los QR generados previamente, descontando el inventario real del lote origen.
        - Encabezado público en orden: Empresa | Cliente | Piezas Producidas | Fecha de Registro.
        - Orden de Fabricación (OF), Órdenes de Trabajo (OT) con Empleado Encargado y Lotes/Series de Insumos (sin SKU ni cantidades de fórmula).
    ''',
    'author': 'Custom Development',
    'license': 'LGPL-3',
    'depends': ['mrp', 'stock', 'hr', 'website'],
    'data': [
        'security/ir.model.access.csv',
        'report/lot_qr_report.xml',
        'wizard/mrp_qr_label_wizard_views.xml',
        'views/mrp_workorder_views.xml',
        'views/stock_lot_views.xml',
        'views/mrp_production_views.xml',
        'views/qr_portal_templates.xml',
    ],
    'installable': True,
    'application': False,
}
