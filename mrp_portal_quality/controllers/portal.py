from collections import OrderedDict
from urllib.parse import urlencode

from odoo import http, _
from odoo.exceptions import AccessError, MissingError
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


class MrpQualityPortal(CustomerPortal):

    def _has_global_quality_access(self):
        user = request.env.user
        if user._is_public():
            return False
        return user._is_internal() or bool(user.partner_id.sudo().x_allow_mrp_quality_portal)

    def _get_allowed_domain(self):
        domain = [('state', '!=', 'cancel')]
        user = request.env.user
        if not user._is_internal():
            partner = user.partner_id.sudo()
            if partner.x_quality_company_ids:
                domain.append(('company_id', 'in', partner.x_quality_company_ids.ids))
            if partner.x_quality_client_ids:
                domain.append(('x_quality_partner_id', 'in', partner.x_quality_client_ids.ids))
        return domain

    def _parse_float(self, val):
        if val is None or str(val).strip() == '':
            return 0.0
        try:
            return float(str(val).strip().replace(',', '.'))
        except ValueError:
            return 0.0

    def _save_quality_values(self, order_sudo, post):
        vals = {
            'x_quality_ph': self._parse_float(post.get('x_quality_ph')),
            'x_quality_ce': self._parse_float(post.get('x_quality_ce')),
            'x_quality_humidity': self._parse_float(post.get('x_quality_humidity')),
            'x_quality_granulometry': (post.get('x_quality_granulometry') or '').strip(),
            'x_quality_moisture_retention': self._parse_float(post.get('x_quality_moisture_retention')),
            'x_quality_status': 'done',
        }
        if 'x_quality_notes' in post:
            vals['x_quality_notes'] = (post.get('x_quality_notes') or '').strip()

        order_sudo.write(vals)

        author_label = (
            request.env.user.display_name
            if not request.env.user._is_public()
            else _('Acceso Externo (QR)')
        )
        summary = _(
            "Calidad capturada por %(author)s — pH: %(ph).2f | CE: %(ce).2f | "
            "Humedad: %(hum).2f%% | Granulometría: %(gran)s | Retención de humedad: %(ret).2f%%"
        ) % {
            'author': author_label,
            'ph': vals['x_quality_ph'],
            'ce': vals['x_quality_ce'],
            'hum': vals['x_quality_humidity'],
            'gran': vals['x_quality_granulometry'] or '-',
            'ret': vals['x_quality_moisture_retention'],
        }
        order_sudo.message_post(body=summary)

    def _search_partner_ids_by_text(self, term):
        Partner = request.env['res.partner'].sudo()
        partners = Partner.search([
            '|', '|', '|',
            ('name', 'ilike', term),
            ('parent_id.name', 'ilike', term),
            ('commercial_partner_id.name', 'ilike', term),
            ('ref', 'ilike', term),
        ])
        return partners.ids

    @http.route(['/my/mrp_quality'], type='http', auth='user', website=True, methods=['GET'])
    def portal_mrp_quality_list(
        self,
        company_id=None,
        partner_id=None,
        client_search=None,
        q_status=None,
        search=None,
        saved_order=None,
        **kw
    ):
        if not self._has_global_quality_access():
            return request.render('mrp_portal_quality.portal_mrp_quality_denied', {})

        Production = request.env['mrp.production'].sudo()

        # Sincronizar clientes faltantes en órdenes recientes antes de listar/buscar
        unsynced = Production.search([('state', '!=', 'cancel'), ('x_quality_partner_id', '=', False)], limit=300)
        if unsynced:
            Production._sync_missing_quality_partners(unsynced)

        base_domain = self._get_allowed_domain()
        all_allowed_orders = Production.search(base_domain)

        available_companies = all_allowed_orders.mapped('company_id').sorted(lambda c: c.name or '')
        available_partners = all_allowed_orders.mapped('x_quality_partner_id').sorted(lambda p: p.display_name or '')
        has_unassigned_partner = any(not o.x_quality_partner_id for o in all_allowed_orders)

        filter_domain = list(base_domain)
        selected_company_id = int(company_id) if company_id and str(company_id).isdigit() else 0
        selected_partner_id = int(partner_id) if partner_id and str(partner_id).lstrip('-').isdigit() else 0
        client_search_term = (client_search or '').strip()
        selected_status = q_status if q_status in ('pending', 'done') else ''
        search_term = (search or '').strip()

        if selected_company_id:
            filter_domain.append(('company_id', '=', selected_company_id))

        # Filtro por cliente: soporta búsqueda por texto libre (client_search) y/o ID (partner_id)
        if client_search_term:
            norm_client = client_search_term.lower()
            matching_partner_ids = self._search_partner_ids_by_text(client_search_term)
            if 'sin cliente' in norm_client:
                if matching_partner_ids:
                    filter_domain.extend([
                        '|',
                        ('x_quality_partner_id', '=', False),
                        ('x_quality_partner_id', 'in', matching_partner_ids),
                    ])
                else:
                    filter_domain.append(('x_quality_partner_id', '=', False))
            else:
                filter_domain.append(('x_quality_partner_id', 'in', matching_partner_ids or [0]))

        if selected_partner_id == -1:
            filter_domain.append(('x_quality_partner_id', '=', False))
        elif selected_partner_id > 0:
            filter_domain.append(('x_quality_partner_id', '=', selected_partner_id))

        if selected_status:
            filter_domain.append(('x_quality_status', '=', selected_status))

        if search_term:
            search_partner_ids = self._search_partner_ids_by_text(search_term)
            if search_partner_ids:
                filter_domain.extend([
                    '|', '|', '|',
                    ('name', 'ilike', search_term),
                    ('origin', 'ilike', search_term),
                    ('product_id.name', 'ilike', search_term),
                    ('x_quality_partner_id', 'in', search_partner_ids),
                ])
            else:
                filter_domain.extend([
                    '|', '|',
                    ('name', 'ilike', search_term),
                    ('origin', 'ilike', search_term),
                    ('product_id.name', 'ilike', search_term),
                ])

        orders = Production.search(filter_domain, order='id desc')

        # Agrupar por Empresa -> Cliente
        company_map = OrderedDict()
        sorted_orders = orders.sorted(
            key=lambda o: (
                o.company_id.name or '',
                0 if o.x_quality_partner_id else 1,
                o.x_quality_partner_id.display_name or '',
                -o.id,
            )
        )

        for order in sorted_orders:
            comp = order.company_id
            if comp.id not in company_map:
                company_map[comp.id] = {
                    'company': comp,
                    'total_orders': 0,
                    'clients_map': OrderedDict(),
                }
            comp_entry = company_map[comp.id]
            comp_entry['total_orders'] += 1

            partner = order.x_quality_partner_id
            p_key = partner.id if partner else 0
            if p_key not in comp_entry['clients_map']:
                comp_entry['clients_map'][p_key] = {
                    'partner_id': p_key,
                    'partner_name': partner.display_name if partner else _('Sin cliente asignado'),
                    'orders': [],
                }
            comp_entry['clients_map'][p_key]['orders'].append(order)

        grouped_data = []
        for comp_entry in company_map.values():
            grouped_data.append({
                'company': comp_entry['company'],
                'total_orders': comp_entry['total_orders'],
                'clients': list(comp_entry['clients_map'].values()),
            })

        values = {
            'grouped_data': grouped_data,
            'total_count': len(orders),
            'available_companies': available_companies,
            'available_partners': available_partners,
            'has_unassigned_partner': has_unassigned_partner,
            'selected_company_id': selected_company_id,
            'selected_partner_id': selected_partner_id,
            'client_search_term': client_search_term,
            'selected_status': selected_status,
            'search_term': search_term,
            'saved_order': saved_order,
            'page_name': 'mrp_quality_list',
        }
        return request.render('mrp_portal_quality.portal_mrp_quality_list_page', values)

    @http.route(['/my/mrp_quality/save'], type='http', auth='user', website=True, methods=['POST'])
    def portal_mrp_quality_save_inline(self, order_id=None, **post):
        if not self._has_global_quality_access():
            return request.redirect('/my/mrp_quality')

        if not order_id or not str(order_id).isdigit():
            return request.redirect('/my/mrp_quality')

        domain = self._get_allowed_domain() + [('id', '=', int(order_id))]
        order_sudo = request.env['mrp.production'].sudo().search(domain, limit=1)
        if not order_sudo:
            return request.redirect('/my/mrp_quality')

        self._save_quality_values(order_sudo, post)

        params = {'saved_order': order_sudo.name}
        for key in ('company_id', 'partner_id', 'client_search', 'q_status', 'search'):
            val = post.get(f'filter_{key}')
            if val:
                params[key] = val
        return request.redirect(f"/my/mrp_quality?{urlencode(params)}")

    @http.route(['/my/mrp_quality/<int:order_id>'], type='http', auth='public', website=True, methods=['GET', 'POST'])
    def portal_mrp_quality(self, order_id, access_token=None, **post):
        has_global = self._has_global_quality_access()
        order_sudo = False

        if has_global:
            domain = self._get_allowed_domain() + [('id', '=', order_id)]
            order_sudo = request.env['mrp.production'].sudo().search(domain, limit=1)

        if not order_sudo:
            try:
                order_sudo = self._document_check_access('mrp.production', order_id, access_token=access_token)
            except (AccessError, MissingError):
                return request.redirect('/my')

        saved = False
        if request.httprequest.method == 'POST':
            self._save_quality_values(order_sudo, post)
            saved = True

        values = {
            'order': order_sudo,
            'token': access_token,
            'saved': saved,
            'has_global_access': has_global,
            'page_name': 'mrp_quality',
        }
        return request.render('mrp_portal_quality.portal_mrp_quality_page', values)
