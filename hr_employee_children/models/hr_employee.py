from odoo import Command, api, fields, models


class HrEmployeeChild(models.Model):
    _name = 'hr.employee.child'
    _description = 'Hijos del Empleado'

    employee_id = fields.Many2one(
        'hr.employee',
        string='Empleado',
        required=True,
        ondelete='cascade',
        index=True,
    )
    name = fields.Char(string='Nombre completo', required=True)
    birthdate = fields.Date(string='Fecha de cumpleaños')


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    has_family_children = fields.Boolean(
        string='¿Tiene hijos?',
        default=False,
    )
    family_child_ids = fields.One2many(
        'hr.employee.child',
        'employee_id',
        string='Detalle de hijos',
    )
    family_children_count = fields.Integer(
        string='Cantidad de hijos',
        compute='_compute_family_children_count',
        store=True,
    )

    @api.depends('has_family_children', 'family_child_ids')
    def _compute_family_children_count(self):
        for employee in self:
            if employee.has_family_children:
                employee.family_children_count = len(employee.family_child_ids)
            else:
                employee.family_children_count = 0

    @api.onchange('has_family_children')
    def _onchange_has_family_children(self):
        if not self.has_family_children:
            self.family_child_ids = [Command.clear()]
