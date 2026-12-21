{
    'name': 'Portal Calidad en Órdenes de Fabricación (Empresas y Clientes)',
    'version': '19.0.3.0.0',
    'category': 'Manufacturing',
    'summary': 'Integra campos de calidad en la pestaña Calidad existente y permite buscar por cliente en el portal web',
    'depends': ['mrp', 'portal'],
    'data': [
        'views/res_partner_views.xml',
        'views/mrp_production_views.xml',
        'views/portal_templates.xml',
    ],
    'installable': True,
    'license': 'LGPL-3',
}
