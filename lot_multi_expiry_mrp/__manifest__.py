# -*- coding: utf-8 -*-
{
    'name': 'Múltiples Fechas de Caducidad por Lote y Trazabilidad en Fabricación',
    'version': '19.0.1.0.1',
    'category': 'Supply Chain/Manufacturing',
    'summary': 'Controla stock por Producto + Lote + Fecha de Caducidad y selección en Orden de Fabricación con trazabilidad completa en Kardex.',
    'description': """
Control de Inventario y Fabricación por Producto + Lote + Fecha de Caducidad (Odoo 19 / Odoo.sh)
================================================================================================
* Permite registrar múltiples ingresos bajo un mismo código de lote con distintas fechas de caducidad sin sobrescribir saldos ni fechas previas.
* Aplica de forma general a todos los productos que tengan habilitada la opción de Fecha de Caducidad.
* En Órdenes de Fabricación (MRP), permite seleccionar primero el código de lote con stock y luego la fecha de caducidad específica (ordenada por FEFO y con auto-selección cuando existe una única fecha).
* Guarda la referencia exacta del registro de stock y el par (código de lote + fecha de caducidad) tanto en el detalle de la Orden de Fabricación como en el Kardex (movimientos de inventario), asegurando trazabilidad hacia lotes terminados y devoluciones/cancelaciones exactas.
    """,
    'author': 'Custom ERP Engineering',
    'license': 'LGPL-3',
    'depends': [
        'stock',
        'product_expiry',
        'mrp',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/stock_lot_views.xml',
        'views/mrp_production_views.xml',
        'views/stock_move_line_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
}
