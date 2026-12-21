{
    'name': 'Portal Calidad en Órdenes de Fabricación (Empresas y Clientes)',
    'version': '19.0.2.0.0',
    'category': 'Manufacturing',
    'summary': 'Vista portal agrupada por empresa y cliente para capturar pH, CE, Humedad, Granulometría y Retención de humedad',
    'depends': ['mrp', 'portal'],
    'data': [
        'views/res_partner_views.xml',
        'views/mrp_production_views.xml',
        'views/portal_templates.xml',
    ],
    'installable': True,
    'license': 'LGPL-3',
}
