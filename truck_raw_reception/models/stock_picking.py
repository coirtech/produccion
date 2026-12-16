from odoo import api, fields, models

TRUCK_CATALOG = [
    ('K1', 'K1', 6.22),
    ('K2', 'K2', 15.26),
    ('K3', 'K3', 15.66),
    ('K4', 'K4', 8.4),
    ('K5', 'K5', 11.0),
    ('21-N', '21-N', 33.0),
    ('J-3', 'J-3', 14.6),
    ('21-D', '21-D', 22.0),
    ('J2', 'J2', 22.0),
    ('J3', 'J3', 4.62),
    ('J4', 'J4', 6.13),
    ('J11', 'J11', 17.46),
    ('21-O', '21-O', 9.0),
    ('21E', '21E', 35.0),
    ('J6', 'J6', 11.0),
    ('J14', 'J14', 82.0),
    ('J15', 'J15', 65.0),
    ('J16', 'J16', 82.0),
    ('J17', 'J17', 68.0),
    ('J18', 'J18', 90.0),
    ('J19_72', 'J19 (72.19 m³)', 72.19),
    ('J19_80', 'J19 (80 m³)', 80.0),
    ('J20', 'J20', 75.0),
    ('J21', 'J21', 75.0),
    ('J22', 'J22', 82.0),
    ('J25', 'J25', 76.289),
    ('21-L', '21-L', 22.0),
    ('21-R', '21-R', 25.0),
]

TRUCK_SELECTION = [(item[0], item[1]) for item in TRUCK_CATALOG]
TRUCK_CAPACITIES = {item[0]: item[2] for item in TRUCK_CATALOG}
TRUCK_LABELS = {item[0]: item[1] for item in TRUCK_CATALOG}
TRUCK_SHORT_CODES = {
    item[0]: ('J19' if item[0].startswith('J19_') else item[0])
    for item in TRUCK_CATALOG
}


def format_capacity_m3(val):
    if not val:
        return ''
    return f"{float(val):.3f}".rstrip('0').rstrip('.')


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    show_truck_info_pdf = fields.Boolean(
        string='Incluir datos de transportista en PDF',
        default=False,
        copy=False,
    )
    entry_time = fields.Char(string='Hora de Recepción', tracking=True, copy=False)
    exit_time = fields.Char(string='Hora de Salida', tracking=True, copy=False)
    truck_plate = fields.Char(string='Placas del Camión', tracking=True, copy=False)
    yard_location = fields.Char(string='Patio', tracking=True, copy=False)
    trailer_box = fields.Char(string='Caja', tracking=True, copy=False)
    truck_code = fields.Selection(
        selection=TRUCK_SELECTION,
        string='Clave de Camión',
        tracking=True,
        copy=False,
    )
    truck_code_short = fields.Char(
        string='Clave Corta Camión',
        compute='_compute_truck_pdf_display',
    )
    load_capacity_m3 = fields.Float(
        string='Capacidad de Carga (m³)',
        digits=(12, 3),
        tracking=True,
        copy=False,
    )
    load_capacity_display = fields.Char(
        string='Capacidad Formateada',
        compute='_compute_truck_pdf_display',
    )
    maturation_time = fields.Char(
        string='Tiempo de Maduración',
        tracking=True,
        copy=False,
    )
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

    @api.depends('truck_code', 'load_capacity_m3')
    def _compute_truck_pdf_display(self):
        for rec in self:
            rec.truck_code_short = TRUCK_SHORT_CODES.get(rec.truck_code, rec.truck_code or '')
            rec.load_capacity_display = format_capacity_m3(rec.load_capacity_m3)

    @api.onchange('truck_code')
    def _onchange_truck_code(self):
        for rec in self:
            if rec.truck_code and rec.truck_code in TRUCK_CAPACITIES:
                rec.load_capacity_m3 = TRUCK_CAPACITIES[rec.truck_code]
