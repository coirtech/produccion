{
    'name': 'MRP QR Public Traceability',
    'version': '19.0.1.3.6',
    'category': 'Manufacturing/Manufacturing',
    'summary': 'QR con URL pública de trazabilidad e impresión por bulto/tarima sin dividir inventario (Empresa, Cliente, Piezas, OF, OT, Empleado e Insumos)',
    'description': '''
        Módulo para Odoo 19 (Odoo.sh) que consolida la genealogía inversa de un lote fabricado:
        - Impresión de etiqueta QR térmica (76x48mm) del lote completo o de múltiples etiquetas por bulto/tarima manteniendo 1 solo lote limpio en inventario.
        - Ficha pública sin encabezado/logo del sitio web: Empresa | Cliente | Piezas Producidas | Fecha de Registro.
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
