from odoo import api, fields, models
from odoo.exceptions import UserError


class MrpQrLabelWizard(models.TransientModel):
    _name = 'mrp.qr.label.wizard'
    _description = 'Asistente de Impresión de Etiquetas QR'

    production_id = fields.Many2one(
        'mrp.production',
        string='Orden de Fabricación',
        readonly=True,
    )
    allowed_lot_ids = fields.Many2many(
        'stock.lot',
        compute='_compute_allowed_lot_ids',
    )
    lot_id = fields.Many2one(
        'stock.lot',
        string='Lote Origen',
        required=True,
        domain="[('id', 'in', allowed_lot_ids)]",
    )
    product_id = fields.Many2one(
        'product.product',
        related='lot_id.product_id',
        string='Producto',
        readonly=True,
    )
    default_partner_id = fields.Many2one(
        'res.partner',
        string='Cliente por Defecto',
    )
    available_qty = fields.Float(
        string='Piezas del Lote',
        compute='_compute_lot_stats',
    )
    mode = fields.Selection(
        selection=[
            ('direct', 'Imprimir etiqueta QR del lote completo (1 etiqueta)'),
            ('bultos', 'Imprimir etiquetas por fardos'),
        ],
        string='Acción a realizar',
        default='direct',
        required=True,
    )
    bulto_label_count = fields.Integer(
        string='Cantidad de Etiquetas / Fardos',
        default=1,
        help='Número de etiquetas físicas a imprimir (ej. 200 fardos) manteniendo 1 solo lote en inventario.',
    )
    bulto_piece_qty = fields.Float(
        string='Piezas por Etiqueta / Fardo',
        default=0.0,
        help='Cantidad de piezas que contiene cada fardo (ej. 6). Aparecerá tanto en la etiqueta impresa como al escanear el QR.',
    )
    bulto_total_qty = fields.Float(
        string='Total de Piezas Etiquetadas',
        compute='_compute_bulto_total_qty',
    )
    line_ids = fields.One2many(
        'mrp.qr.label.wizard.line',
        'wizard_id',
        string='Líneas (Histórico)',
    )

    @api.depends('production_id', 'lot_id')
    def _compute_allowed_lot_ids(self):
        for wiz in self:
            if wiz.production_id:
                base_lots = wiz.production_id._get_produced_lots()
                child_lots = base_lots.mapped('qr_child_lot_ids')
                wiz.allowed_lot_ids = base_lots | child_lots
            elif wiz.lot_id:
                wiz.allowed_lot_ids = wiz.lot_id | wiz.lot_id.qr_child_lot_ids
            else:
                wiz.allowed_lot_ids = self.env['stock.lot'].search([], limit=100)

    @api.depends('lot_id')
    def _compute_lot_stats(self):
        for wiz in self:
            if wiz.lot_id:
                avail = wiz.lot_id._get_available_qty_to_split()
                base_qty = wiz.lot_id._get_base_lot_initial_qty()
                wiz.available_qty = max(avail, base_qty)
            else:
                wiz.available_qty = 0.0

    @api.depends('bulto_label_count', 'bulto_piece_qty')
    def _compute_bulto_total_qty(self):
        for wiz in self:
            wiz.bulto_total_qty = max(0, wiz.bulto_label_count) * max(0.0, wiz.bulto_piece_qty)

    def _sync_lot_customer_if_set(self):
        if self.default_partner_id and self.lot_id:
            main_partner = self.lot_id._get_main_customer_partner(self.default_partner_id)
            if main_partner and self.lot_id.sudo().qr_partner_id != main_partner:
                self.lot_id.sudo().write({'qr_partner_id': main_partner.id})

    def action_confirm_and_print(self):
        self.ensure_one()
        ReportAction = self.env.ref('mrp_qr_public_traceability.action_report_lot_qr_traceability')

        # MODO 1: Impresión directa del lote seleccionado (1 etiqueta, sin tocar stock.quant)
        if self.mode == 'direct':
            self.lot_id._ensure_qr_token()
            self._sync_lot_customer_if_set()
            return ReportAction.report_action(self.lot_id)

        # MODO 2: Etiquetas por Fardos (NO divide stock.lot ni altera stock.quant en inventario)
        if self.mode == 'bultos':
            if self.bulto_label_count <= 0:
                raise UserError('Ingresa una Cantidad de Etiquetas / Fardos mayor a 0 (ej. 200).')
            if self.bulto_label_count > 1000:
                raise UserError('El máximo permitido por impresión es de 1,000 etiquetas a la vez.')
            if self.bulto_piece_qty <= 0:
                raise UserError('Ingresa las Piezas por Etiqueta / Fardo mayor a 0 (ej. 6).')

            max_lot_qty = max(
                self.lot_id._get_available_qty_to_split(),
                self.lot_id._get_base_lot_initial_qty(),
            )
            total_bultos_qty = self.bulto_label_count * self.bulto_piece_qty
            if max_lot_qty > 0 and total_bultos_qty - max_lot_qty > 1e-5:
                raise UserError(
                    f"El total de piezas en las etiquetas ({self.bulto_label_count} × {self.bulto_piece_qty:,.2f} = "
                    f"{total_bultos_qty:,.2f}) supera las piezas del lote {self.lot_id.name} ({max_lot_qty:,.2f})."
                )

            self.lot_id._ensure_qr_token()
            self._sync_lot_customer_if_set()

            bulto_data = {
                'lot_ids': self.lot_id.ids,
                'qr_bulto_mode': True,
                'qr_bulto_count': int(self.bulto_label_count),
                'qr_bulto_qty': float(self.bulto_piece_qty),
                'qr_bulto_numbering': False,
            }
            return ReportAction.report_action(self.lot_id, data=bulto_data)

        raise UserError('Selecciona un modo de impresión válido.')


class MrpQrLabelWizardLine(models.TransientModel):
    _name = 'mrp.qr.label.wizard.line'
    _description = 'Línea de División de Lote para Etiqueta QR (Histórico)'

    wizard_id = fields.Many2one(
        'mrp.qr.label.wizard',
        required=True,
        ondelete='cascade',
    )
    lot_name = fields.Char(
        string='Sub-lote',
    )
    quantity = fields.Float(
        string='Piezas',
        default=0.0,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Cliente',
    )
