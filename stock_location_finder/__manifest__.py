# -*- coding: utf-8 -*-
{
    'name': 'Consulta de Stock y Ubicaciones (Solo Lectura)',
    'version': '19.0.1.3.0',
    'category': 'Inventory/Inventory',
    'summary': 'Menú desplegable de Consulta de Stock con opciones de Ubicación e Historial (Entradas/Salidas en colores) sin permisos de edición',
    'author': 'Custom',
    'license': 'LGPL-3',
    'depends': ['stock'],
    'data': [
        'security/stock_finder_security.xml',
        'security/ir.model.access.csv',
        'views/stock_quant_readonly_views.xml',
        'views/stock_move_line_readonly_views.xml',
    ],
    'installable': True,
    'application': False,
}
