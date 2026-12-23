from dateutil.relativedelta import relativedelta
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
    birthdate = fields.Date(string='Fecha de nacimiento')
    age = fields.Integer(
        string='Edad',
        compute='_compute_age',
    )

    @api.depends('birthdate')
    def _compute_age(self):
        today = fields.Date.context_today(self)
        for child in self:
            if child.birthdate and child.birthdate <= today:
                child.age = relativedelta(today, child.birthdate).years
            else:
                child.age = 0

    @api.depends('name', 'birthdate', 'age')
    def _compute_display_name(self):
        for child in self:
            name = child.name or ''
            if child.birthdate:
                date_str = child.birthdate.strftime('%d/%m/%Y')
                age_label = 'año' if child.age == 1 else 'años'
                child.display_name = f"{name} ({date_str} - {child.age} {age_label})"
            else:
                child.display_name = name


class HrEmployeeAllergy(models.Model):
    _name = 'hr.employee.allergy'
    _description = 'Alergias del Empleado'

    employee_id = fields.Many2one(
        'hr.employee',
        string='Empleado',
        required=True,
        ondelete='cascade',
        index=True,
    )
    name = fields.Char(string='Alergia', required=True)
    notes = fields.Char(string='Observaciones')


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    # --- Hijos (restringidos a RR. HH. como el resto de datos privados) ---
    has_family_children = fields.Boolean(
        string='¿Tiene hijos?',
        default=False,
        groups='hr.group_hr_user',
    )
    family_child_ids = fields.One2many(
        'hr.employee.child',
        'employee_id',
        string='Detalle de hijos',
        groups='hr.group_hr_user',
    )
    family_children_count = fields.Integer(
        string='Cantidad de hijos',
        compute='_compute_family_children_count',
        store=True,
        groups='hr.group_hr_user',
    )

    # --- Alergias (restringidas a RR. HH. como el resto de datos privados) ---
    has_employee_allergies = fields.Boolean(
        string='¿Tiene alergias?',
        default=False,
        groups='hr.group_hr_user',
    )
    employee_allergy_ids = fields.One2many(
        'hr.employee.allergy',
        'employee_id',
        string='Detalle de alergias',
        groups='hr.group_hr_user',
    )
    employee_allergies_count = fields.Integer(
        string='Cantidad de alergias',
        compute='_compute_employee_allergies_count',
        store=True,
        groups='hr.group_hr_user',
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

    @api.depends('has_employee_allergies', 'employee_allergy_ids')
    def _compute_employee_allergies_count(self):
        for employee in self:
            if employee.has_employee_allergies:
                employee.employee_allergies_count = len(employee.employee_allergy_ids)
            else:
                employee.employee_allergies_count = 0

    @api.onchange('has_employee_allergies')
    def _onchange_has_employee_allergies(self):
        if not self.has_employee_allergies:
            self.employee_allergy_ids = [Command.clear()]
