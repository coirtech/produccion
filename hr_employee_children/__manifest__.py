{
    'name': 'Empleados - Información de Hijos y Alergias',
    'version': '19.0.1.1.0',
    'category': 'Human Resources/Employees',
    'summary': 'Agrega registro detallado de hijos (con edad) y alergias con filtros de búsqueda en Empleados',
    'depends': ['hr'],
    'data': [
        'security/ir.model.access.csv',
        'views/hr_employee_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
