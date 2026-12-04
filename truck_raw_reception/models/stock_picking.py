from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    truck_plate = fields.Char(string='Placas del Camión', tracking=True, copy=False)
    trailer_box = fields.Char(string='Caja', tracking=True, copy=False)
    driver_name = fields.Char(string='Chofer', tracking=True, copy=False)
    driver_phone = fields.Char(string='Celular', tracking=True, copy=False)
    seal_number = fields.Char(string='Sello', tracking=True, copy=False)
    carrier_line = fields.Char(string='Línea', tracking=True, copy=False)
    reception_employee_id = fields.Many2one(
        'hr.employee',
        string='Recibido por vigilancia',
        tracking=True,
        copy=False,
    )
