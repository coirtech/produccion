{
    'name': 'Portal Calidad en Orden de Fabricación (QR)',
    'version': '19.0.1.0.0',
    'category': 'Manufacturing',
    'summary': 'Permite a usuarios externos llenar datos de calidad vía enlace/QR',
    'depends': ['mrp', 'portal'],
    'data': [
        'views/mrp_production_views.xml',
        'views/portal_templates.xml',
    ],
    'installable': True,
    'license': 'LGPL-3',
}
