from odoo import api, fields, models


class HrEmployeeChild(models.Model):
    _name = 'hr.employee.child'
    _description = 'Hijos del Empleado'

    employee_id = fields.Many2one(
        'hr.employee',
        string='Empleado',
        required=True,
        ondelete='cascade',
    )
    name = fields.Char(string='Nombre completo', required=True)
    birthdate = fields.Date(string='Fecha de cumpleaños')


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    has_children = fields.Boolean(
        string='¿Tiene hijos?',
        default=False,
    )
    child_ids = fields.One2many(
        'hr.employee.child',
        'employee_id',
        string='Hijos',
    )
    children_count = fields.Integer(
        string='Cantidad de hijos',
        compute='_compute_children_count',
        store=True,
    )

    @api.depends('has_children', 'child_ids')
    def _compute_children_count(self):
        for employee in self:
            count = len(employee.child_ids) if employee.has_children else 0
            employee.children_count = count
            if 'children' in employee._fields:
                employee.children = count

    @api.onchange('has_children')
    def _onchange_has_children(self):
        if not self.has_children:
            self.child_ids = [(5, 0, 0)]
