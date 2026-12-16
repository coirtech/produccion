# -*- coding: utf-8 -*-
{
    'name': 'COIRTECH | Auditoría de Usuarios',
    'version': '19.0.1.2.0',
    'category': 'Administration/Security',
    'summary': 'Bitácora ligera e inmutable de movimientos de usuarios, multi-empresa para Odoo 19.sh',
    'description': """
COIRTECH - Módulo de Auditoría de Usuarios (v1.2)
=================================================
- Almacenamiento JSONB ligero optimizado para Odoo 19.sh.
- Consolidación automática en 1 sola línea de movimientos consecutivos del mismo usuario sobre el mismo documento (ventana en segundos configurable) mostrando todos los procesos en el detalle.
- Etiquetas de campos traducidas automáticamente al Español vía fields_get().
- Descarga en PDF (individual desde el detalle o masiva desde la lista).
- Interruptor general para pausar/activar el registro a voluntad dejando constancia de seguridad.
- Soporte multi-empresa, inmutabilidad estricta y acceso exclusivo para administradores autorizados.
    """,
    'author': 'COIRTECH',
    'license': 'LGPL-3',
    'depends': ['base', 'web', 'mail', 'base_import'],
    'data': [
        'security/audit_security.xml',
        'security/ir.model.access.csv',
        'data/ir_cron_data.xml',
        'report/audit_log_report.xml',
        'views/audit_log_views.xml',
        'views/audit_rule_views.xml',
        'views/audit_archive_views.xml',
        'views/audit_control_views.xml',
        'views/audit_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'coirtech_audit_log/static/src/scss/audit_dashboard.scss',
            'coirtech_audit_log/static/src/xml/audit_kpi_banner.xml',
            'coirtech_audit_log/static/src/js/audit_list_view.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': True,
}
