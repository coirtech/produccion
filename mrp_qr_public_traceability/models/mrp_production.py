from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


QR_QUALITY_VALUE_FIELDS = {
    'qr_quality_ph',
    'qr_quality_ce',
    'qr_quality_humidity',
    'qr_quality_granulometry',
    'qr_quality_moisture_retention',
}

QR_QUALITY_LOCK_META_FIELDS = {
    'qr_quality_locked',
    'qr_quality_locked_by',
    'qr_quality_locked_date',
}


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    qr_partner_id = fields.Many2one(
        'res.partner',
        string='Cliente (Trazabilidad QR)',
        help='Cliente principal asignado a esta Orden de Fabricación para mostrar en el certificado QR. '
             'Si se deja vacío, el sistema detecta automáticamente el cliente principal desde el Pedido de Venta o la Entrega.',
    )

    # Parámetros de Control de Calidad (texto libre, con seguimiento en chatter y sin copiarse al duplicar OF)
    qr_quality_ph = fields.Char(
        string='pH',
        copy=False,
        tracking=True,
        help='Valor o rango de pH del lote fabricado (ej. 5.8 - 6.2).',
    )
    qr_quality_ce = fields.Char(
        string='CE',
        copy=False,
        tracking=True,
        help='Conductividad Eléctrica del lote fabricado (ej. 0.45 mS/cm).',
    )
    qr_quality_humidity = fields.Char(
        string='Humedad',
        copy=False,
        tracking=True,
        help='Porcentaje o nivel de humedad (ej. 62%).',
    )
    qr_quality_granulometry = fields.Char(
        string='Granulometría',
        copy=False,
        tracking=True,
        help='Especificación de granulometría (ej. Media / Estándar).',
    )
    qr_quality_moisture_retention = fields.Char(
        string='Retención de humedad',
        copy=False,
        tracking=True,
        help='Capacidad de retención de humedad (ej. 78%).',
    )

    # Control de bloqueo de edición de Calidad (QR)
    qr_quality_locked = fields.Boolean(
        string='Calidad Bloqueada',
        default=False,
        copy=False,
        tracking=True,
    )
    qr_quality_locked_by = fields.Many2one(
        'res.users',
        string='Validado y Bloqueado por',
        readonly=True,
        copy=False,
    )
    qr_quality_locked_date = fields.Datetime(
        string='Fecha de Bloqueo',
        readonly=True,
        copy=False,
    )
    qr_can_unlock_quality = fields.Boolean(
        string='Puede Desbloquear Calidad',
        compute='_compute_qr_can_unlock_quality',
    )

    @api.model
    def _is_qr_general_admin(self):
        """Verifica si el usuario actual es Administrador general de Odoo (Ajustes / Permisos de acceso)."""
        if self.env.is_admin() or self.env.user.has_group('base.group_system'):
            return True
        erp_mgr_group = self.env.ref('base.group_erp_manager', raise_if_not_found=False)
        if erp_mgr_group and self.env.user.has_group('base.group_erp_manager'):
            return True
        return False

    def _compute_qr_can_unlock_quality(self):
        is_admin = self._is_qr_general_admin()
        for mo in self:
            mo.qr_can_unlock_quality = is_admin

    def write(self, vals):
        touched_quality = QR_QUALITY_VALUE_FIELDS.intersection(vals.keys())
        touched_lock_meta = QR_QUALITY_LOCK_META_FIELDS.intersection(vals.keys())

        if (touched_quality or touched_lock_meta) and not self.env.su and not self.env.context.get('allow_qr_quality_lock_change'):
            if touched_lock_meta:
                if vals.get('qr_quality_locked') is False and not self._is_qr_general_admin():
                    raise AccessError('Solo un Administrador puede desbloquear los parámetros de calidad.')
            if touched_quality:
                locked_mos = self.filtered('qr_quality_locked')
                if locked_mos:
                    names = ', '.join(locked_mos.mapped('name'))
                    raise UserError(
                        f'Los parámetros de Calidad (QR) están bloqueados en la orden {names}. '
                        f'Un Administrador debe desbloquearlos antes de poder modificarlos.'
                    )
        return super().write(vals)

    def action_lock_qr_quality(self):
        """Valida que exista al menos un dato capturado, publica en el QR y bloquea la edición de calidad."""
        for mo in self:
            if mo.qr_quality_locked:
                continue
            params = mo._get_traceability_quality_params(only_validated=False)
            if not params:
                raise UserError(
                    'Captura al menos un parámetro de calidad (pH, CE, Humedad, Granulometría o Retención de humedad) '
                    'antes de validar y publicar en el QR.'
                )
            now_dt = fields.Datetime.now()
            mo.with_context(allow_qr_quality_lock_change=True).write({
                'qr_quality_locked': True,
                'qr_quality_locked_by': self.env.user.id,
                'qr_quality_locked_date': now_dt,
            })
            if hasattr(mo, 'message_post'):
                summary = ', '.join(f"{p['label']}: {p['value']}" for p in params)
                mo.message_post(
                    body=f"Parámetros de Calidad (QR) validados, publicados en QR y bloqueados ({summary})."
                )

    def action_unlock_qr_quality(self):
        """Permite únicamente a Administradores generales reabrir la edición (ocultando temporalmente del QR hasta revalidar)."""
        if not self._is_qr_general_admin():
            raise AccessError('Solo los Administradores pueden desbloquear los parámetros de calidad.')
        for mo in self:
            if not mo.qr_quality_locked:
                continue
            mo.with_context(allow_qr_quality_lock_change=True).write({
                'qr_quality_locked': False,
                'qr_quality_locked_by': False,
                'qr_quality_locked_date': False,
            })
            if hasattr(mo, 'message_post'):
                mo.message_post(
                    body="Parámetros de Calidad (QR) desbloqueados por Administrador para corrección (ocultos en QR hasta volver a validar)."
                )

    def _get_traceability_quality_params(self, only_validated=True):
        """Devuelve la lista ordenada de parámetros de calidad capturados.
        Si only_validated=True (certificado público QR), solo devuelve datos cuando qr_quality_locked es True."""
        self.ensure_one()
        if only_validated and not self.qr_quality_locked:
            return []
        specs = [
            ('pH', self.qr_quality_ph),
            ('CE', self.qr_quality_ce),
            ('Humedad', self.qr_quality_humidity),
            ('Granulometría', self.qr_quality_granulometry),
            ('Retención de humedad', self.qr_quality_moisture_retention),
        ]
        result = []
        for label, raw_val in specs:
            val = (raw_val or '').strip()
            if val:
                result.append({
                    'label': label,
                    'value': val,
                })
        return result

    def _get_main_customer_partner(self, partner):
        """Devuelve siempre el cliente comercial / empresa matriz (nunca una dirección de entrega o factura hija)."""
        if not partner:
            return self.env['res.partner']
        p = partner.sudo()
        if p.commercial_partner_id:
            p = p.commercial_partner_id
        visited = set()
        while p.parent_id and not p.is_company and p.id not in visited:
            visited.add(p.id)
            p = p.parent_id
        return p

    def _get_picking_main_customer(self, picking):
        if not picking:
            return self.env['res.partner']
        pk = picking.sudo()
        if 'sale_id' in pk._fields and pk.sale_id and pk.sale_id.partner_id:
            return self._get_main_customer_partner(pk.sale_id.partner_id)
        if pk.partner_id:
            return self._get_main_customer_partner(pk.partner_id)
        return self.env['res.partner']

    def _get_traceability_customer_record(self, lot=False):
        """Devuelve siempre el res.partner PRINCIPAL (commercial_partner_id) con prioridad:
        1. Campo explícito qr_partner_id en la Orden de Fabricación.
        2. Pedido de Venta vinculado (sale_id, reference_ids.sale_ids o procurement_group_id).
        3. Campo origin si coincide con un Pedido de Venta (sale.order) o Albarán (stock.picking).
        4. Albarán de entrega de salida donde se haya enviado este lote."""
        self.ensure_one()
        if self.qr_partner_id:
            return self._get_main_customer_partner(self.qr_partner_id)

        if 'sale_id' in self._fields and self.sale_id and self.sale_id.partner_id:
            return self._get_main_customer_partner(self.sale_id.partner_id)

        if 'reference_ids' in self._fields and self.reference_ids:
            refs = self.reference_ids.sudo()
            if 'sale_ids' in refs._fields and refs.sale_ids:
                so_with_partner = refs.sale_ids.filtered(lambda s: s.partner_id)
                if so_with_partner:
                    return self._get_main_customer_partner(so_with_partner[0].partner_id)

        if 'procurement_group_id' in self._fields and self.procurement_group_id:
            pg = self.procurement_group_id.sudo()
            if 'sale_id' in pg._fields and pg.sale_id and pg.sale_id.partner_id:
                return self._get_main_customer_partner(pg.sale_id.partner_id)
            if 'partner_id' in pg._fields and pg.partner_id:
                return self._get_main_customer_partner(pg.partner_id)

        if self.origin:
            origins = [o.strip() for o in self.origin.split(',') if o.strip()]
            if origins:
                if 'sale.order' in self.env:
                    sale_order = self.env['sale.order'].sudo().search([('name', 'in', origins)], limit=1)
                    if sale_order and sale_order.partner_id:
                        return self._get_main_customer_partner(sale_order.partner_id)
                picking_origin = self.env['stock.picking'].sudo().search([('name', 'in', origins)], limit=1)
                if picking_origin:
                    pk_partner = self._get_picking_main_customer(picking_origin)
                    if pk_partner:
                        return pk_partner

        if lot:
            out_lines = self.env['stock.move.line'].sudo().search([
                ('lot_id', '=', lot.id),
                ('picking_id.picking_type_code', '=', 'outgoing'),
                ('picking_id.partner_id', '!=', False),
                ('state', '!=', 'cancel'),
            ], order='id desc', limit=1)
            if out_lines and out_lines.picking_id:
                return self._get_picking_main_customer(out_lines.picking_id)

        return self.env['res.partner']

    def _get_traceability_customer_name(self, lot=False):
        self.ensure_one()
        partner = self._get_traceability_customer_record(lot=lot)
        return (partner.name or partner.display_name or '') if partner else ''

    def _get_produced_lots(self):
        self.ensure_one()
        lots = self.move_finished_ids.mapped('move_line_ids.lot_id')
        if not lots and 'lot_producing_ids' in self._fields and self.lot_producing_ids:
            lots = self.lot_producing_ids
        if not lots and 'lot_producing_id' in self._fields and self.lot_producing_id:
            lots = self.lot_producing_id
        return lots

    def action_print_qr_traceability_labels(self):
        """Abre el asistente que permite imprimir el QR del lote completo o por fardos."""
        self.ensure_one()
        lots = self._get_produced_lots()
        if not lots:
            raise UserError(
                'Esta Orden de Fabricación aún no tiene un Lote / Número de Serie asignado al producto final.'
            )
        lots._ensure_qr_token()
        partner = self._get_traceability_customer_record(lot=lots[0])
        return {
            'name': 'Impresión de Etiquetas QR de Trazabilidad',
            'type': 'ir.actions.act_window',
            'res_model': 'mrp.qr.label.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                **self.env.context,
                'allowed_company_ids': list(set(self.env.companies.ids + ([self.company_id.id] if self.company_id else []))),
                'default_production_id': self.id,
                'default_lot_id': lots[0].id,
                'default_default_partner_id': partner.id if partner else False,
            },
        }
