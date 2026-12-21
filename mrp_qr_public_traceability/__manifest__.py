{
    'name': 'MRP QR Public Traceability',
    'version': '19.0.1.3.9',
    'category': 'Manufacturing/Manufacturing',
    'summary': 'QR con URL pública de trazabilidad, parámetros de calidad desplegables e impresión por fardos sin dividir inventario',
    'description': '''
        Módulo para Odoo 19 (Odoo.sh) que consolida la genealogía inversa y parámetros de calidad de un lote fabricado:
        - Impresión de etiqueta QR térmica (76x48mm) del lote completo o por fardos manteniendo 1 solo lote limpio en inventario.
        - Pestaña Calidad (QR) en la Orden de Fabricación: pH, CE, Humedad, Granulometría y Retención de humedad.
        - Ficha pública sin encabezado/logo del sitio web y con secciones desplegables abiertas por defecto y colapsables (OTs, Calidad e Insumos).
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
