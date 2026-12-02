from odoo import fields, models


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    qr_assigned_employee_id = fields.Many2one(
        'hr.employee',
        string='Empleado Encargado (Trazabilidad QR)',
        help='Empleado asignado directamente a esta Orden de Trabajo para aparecer en el certificado QR.'
    )

    def _get_traceability_employee_names(self):
        """Devuelve el nombre del empleado asignado en la OT con respaldo automático
        a campos nativos de Odoo 19 (employee_assigned_ids, employee_id, productividad o responsable)."""
        self.ensure_one()
        names = []

        # 1. Campo explícito del módulo
        if self.qr_assigned_employee_id:
            names.append(self.qr_assigned_employee_id.name)

        # 2. Campos estándar de Odoo Enterprise / Shop Floor si están instalados
        if not names and 'employee_assigned_ids' in self._fields and self.employee_assigned_ids:
            names.extend(self.employee_assigned_ids.mapped('name'))

        if not names and 'employee_id' in self._fields and self.employee_id:
            names.append(self.employee_id.name)

        # 3. Registros de tiempo/productividad con empleado
        if not names and 'time_ids' in self._fields:
            for time_line in self.time_ids:
                if 'employee_id' in time_line._fields and time_line.employee_id:
                    if time_line.employee_id.name not in names:
                        names.append(time_line.employee_id.name)
                elif time_line.user_id and time_line.user_id.name not in names:
                    names.append(time_line.user_id.name)

        # 4. Respaldo al responsable de la OF
        if not names and self.production_id and self.production_id.user_id:
            names.append(self.production_id.user_id.name)

        return ', '.join(names) if names else 'No asignado'
