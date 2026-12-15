# -*- coding: utf-8 -*-
{
    'name': 'Consulta de Stock y Ubicaciones (Solo Lectura)',
    'version': '19.0.1.0.1',
    'category': 'Inventory/Inventory',
    'summary': 'Pestaña de búsqueda de existencias y ubicaciones sin permisos de edición',
    'author': 'Custom',
    'license': 'LGPL-3',
    'depends': ['stock'],
    'data': [
        'security/stock_finder_security.xml',
        'security/ir.model.access.csv',
        'views/stock_quant_readonly_views.xml',
    ],
    'installable': True,
    'application': False,
}
