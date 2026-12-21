from urllib.parse import quote
from odoo import api, fields, models


class MrpProduction(models.Model):
    _name = 'mrp.production'
    _inherit = ['mrp.production', 'portal.mixin']

    x_quality_partner_id = fields.Many2one(
        'res.partner',
        string='Cliente',
        tracking=True,
        index=True,
    )
    x_quality_status = fields.Selection(
        [
            ('pending', 'Pendiente'),
            ('done', 'Capturado'),
        ],
        string='Estado Calidad',
        default='pending',
        tracking=True,
    )
    x_quality_ph = fields.Float(
        string='pH',
        digits=(16, 2),
        tracking=True,
    )
    x_quality_ce = fields.Float(
        string='CE',
        digits=(16, 2),
        tracking=True,
    )
    x_quality_humidity = fields.Float(
        string='Humedad (%)',
        digits=(16, 2),
        tracking=True,
    )
    x_quality_granulometry = fields.Char(
        string='Granulometría',
        tracking=True,
    )
    x_quality_moisture_retention = fields.Float(
        string='Retención de humedad (%)',
        digits=(16, 2),
        tracking=True,
    )
    x_quality_notes = fields.Text(
        string='Observaciones',
        tracking=True,
    )
    portal_quality_url = fields.Char(
        string='Enlace Externo Calidad (QR)',
        compute='_compute_portal_quality_url',
    )
    portal_quality_qr_url = fields.Char(
        string='URL Imagen QR',
        compute='_compute_portal_quality_url',
    )

    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        """Si ya existe una pestaña de Calidad en la orden (ej. Studio u otro módulo),
        mueve todos los campos a esa primera pestaña de Calidad y elimina la 2da pestaña."""
        res = super()._get_view(view_id=view_id, view_type=view_type, **options)
        if view_type != 'form' or not isinstance(res, tuple) or len(res) != 2:
            return res
        arch, view = res
        try:
            our_pages = arch.xpath("//notebook/page[@name='mrp_portal_quality_tab']")
            if our_pages:
                our_page = our_pages[0]
                target_page = None
                for page in arch.xpath("//notebook/page"):
                    if page is our_page:
                        continue
                    if page.get('invisible') in ('1', 'True', 'true'):
                        continue
                    p_str = (page.get('string') or '').strip().lower()
                    p_name = (page.get('name') or '').strip().lower()
                    if (
                        'calidad' in p_str
                        or 'quality' in p_str
                        or 'calidad' in p_name
                        or 'quality' in p_name
                    ):
                        target_page = page
                        break

                if target_page is not None:
                    existing_fields = set(target_page.xpath(".//field/@name"))
                    existing_buttons = set(target_page.xpath(".//button/@name"))
                    for dup_field in our_page.xpath(".//field"):
                        if dup_field.get('name') in existing_fields:
                            parent = dup_field.getparent()
                            if parent is not None:
                                parent.remove(dup_field)
                    for dup_btn in our_page.xpath(".//button"):
                        if dup_btn.get('name') in existing_buttons:
                            parent = dup_btn.getparent()
                            if parent is not None:
                                parent.remove(dup_btn)

                    for child in list(our_page):
                        target_page.append(child)
                    parent = our_page.getparent()
                    if parent is not None:
                        parent.remove(our_page)
        except Exception:
            pass
        return arch, view

    @api.model
    def _get_custom_partner_field_names(self):
        """Detecta campos Cliente existentes en mrp.production (Studio o personalizados)."""
        candidates = []
        excluded = {'x_quality_partner_id', 'subcontractor_id', 'vendor_id'}
        priority_names = (
            'partner_id',
            'x_studio_cliente',
            'x_studio_partner_id',
            'x_cliente',
            'x_cliente_id',
            'x_partner_id',
            'customer_id',
            'client_id',
        )
        for fname in priority_names:
            field = self._fields.get(fname)
            if field and field.type == 'many2one' and field.comodel_name == 'res.partner':
                candidates.append(fname)
        for fname, field in self._fields.items():
            if fname in excluded or fname in candidates:
                continue
            if field.type == 'many2one' and field.comodel_name == 'res.partner':
                label = (field.string or '').lower()
                if any(k in fname.lower() or k in label for k in ('client', 'cliente', 'customer', 'partner')):
                    if 'subcontract' not in fname.lower() and 'proveedor' not in label:
                        candidates.append(fname)
        return candidates

    @api.model
    def _sync_missing_quality_partners(self, orders=None):
        """Sincroniza automáticamente el cliente desde campos existentes o pedidos de venta."""
        Production = self.sudo()
        if orders is None:
            orders = Production.search([('x_quality_partner_id', '=', False)])
        else:
            orders = orders.sudo().filtered(lambda o: not o.x_quality_partner_id)

        if not orders:
            return

        custom_fields = Production._get_custom_partner_field_names()

        # Pre-cargar órdenes de venta por origen en una sola consulta
        so_partner_by_name = {}
        if 'sale.order' in self.env:
            origin_tokens = set()
            for o in orders:
                if o.origin:
                    for tok in o.origin.split(','):
                        tok = tok.strip()
                        if tok:
                            origin_tokens.add(tok)
            if origin_tokens:
                sale_orders = self.env['sale.order'].sudo().search([
                    ('name', 'in', list(origin_tokens)),
                ])
                for so in sale_orders:
                    if so.partner_id:
                        so_partner_by_name[so.name] = so.partner_id.id

        has_sale_line = 'sale_line_id' in Production._fields
        has_move_dest = (
            'move_dest_ids' in Production._fields
            and 'stock.move' in self.env
            and 'sale_line_id' in self.env['stock.move']._fields
        )
        has_ref_ids = 'reference_ids' in Production._fields
        has_proc_group = 'procurement_group_id' in Production._fields

        for order in orders:
            partner_id = False

            for fname in custom_fields:
                val = order[fname]
                if val:
                    partner_id = val.id
                    break

            if not partner_id and has_sale_line and order.sale_line_id:
                partner_id = order.sale_line_id.order_id.partner_id.id

            if not partner_id and has_move_dest and order.move_dest_ids:
                dest_partners = order.move_dest_ids.mapped('sale_line_id.order_id.partner_id')
                if dest_partners:
                    partner_id = dest_partners[0].id

            if not partner_id and has_ref_ids and order.reference_ids:
                refs = order.reference_ids
                if 'sale_ids' in refs._fields:
                    ref_partners = refs.mapped('sale_ids.partner_id')
                    if ref_partners:
                        partner_id = ref_partners[0].id

            if not partner_id and has_proc_group and order.procurement_group_id:
                pg = order.procurement_group_id
                if 'sale_id' in pg._fields and pg.sale_id and pg.sale_id.partner_id:
                    partner_id = pg.sale_id.partner_id.id
                elif 'partner_id' in pg._fields and pg.partner_id:
                    partner_id = pg.partner_id.id

            if not partner_id and order.origin and so_partner_by_name:
                for tok in order.origin.split(','):
                    tok = tok.strip()
                    if tok in so_partner_by_name:
                        partner_id = so_partner_by_name[tok]
                        break

            if partner_id:
                order.write({'x_quality_partner_id': partner_id})

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        missing = records.filtered(lambda r: not r.x_quality_partner_id)
        if missing:
            self._sync_missing_quality_partners(missing)
        return records

    def _compute_access_url(self):
        super()._compute_access_url()
        for order in self:
            order.access_url = f'/my/mrp_quality/{order.id}'

    def _compute_portal_quality_url(self):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        for order in self:
            if order.id:
                token = order._portal_ensure_token()
                full_url = f"{base_url}/my/mrp_quality/{order.id}?access_token={token}"
                order.portal_quality_url = full_url
                order.portal_quality_qr_url = (
                    f"/report/barcode/?barcode_type=QR&value={quote(full_url, safe='')}&width=180&height=180"
                )
            else:
                order.portal_quality_url = False
                order.portal_quality_qr_url = False

    def action_generate_quality_link(self):
        for order in self:
            order._portal_ensure_token()
        return True
