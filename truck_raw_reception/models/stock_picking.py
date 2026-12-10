from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    show_truck_info_pdf = fields.Boolean(
        string='Incluir datos de transportista en PDF',
        default=False,
        copy=False,
    )
    truck_plate = fields.Char(string='Placas del Camión', tracking=True, copy=False)
    trailer_box = fields.Char(string='Caja', tracking=True, copy=False)
    driver_name = fields.Char(string='Chofer', tracking=True, copy=False)
    driver_phone = fields.Char(string='Celular', tracking=True, copy=False)
    seal_number = fields.Char(string='Sello', tracking=True, copy=False)
    carrier_line = fields.Char(string='Línea', tracking=True, copy=False)
    expiration_date = fields.Date(string='Fecha de Vencimiento', tracking=True, copy=False)
    reception_employee_id = fields.Many2one(
        'hr.employee',
        string='Recibido por vigilancia',
        tracking=True,
        copy=False,
    )
