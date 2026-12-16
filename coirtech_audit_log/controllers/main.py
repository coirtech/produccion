# -*- coding: utf-8 -*-
import json
from odoo import http
from odoo.http import request

try:
    from odoo.addons.web.controllers.home import Home
except ImportError:
    Home = None

try:
    from odoo.addons.web.controllers.session import Session
except ImportError:
    Session = None

try:
    from odoo.addons.web.controllers.export import ExcelExport, CSVExport
except ImportError:
    ExcelExport = None
    CSVExport = None


if Home is not None:
    class AuditHomeController(Home):

        @http.route()
        def web_login(self, redirect=None, **kw):
            response = super().web_login(redirect=redirect, **kw)
            try:
                if request.httprequest.method == 'POST' and request.session.uid:
                    user = request.env['res.users'].sudo().browse(request.session.uid).exists()
                    if user:
                        request.env['audit.log'].sudo()._log_event(
                            action_type='login',
                            module_name='Acceso / Seguridad',
                            model_name='res.users',
                            res_id=user.id,
                            res_name=f"Inicio de sesión: {user.name}",
                            company_id=user.company_id.id,
                            rows=[
                                {'label': 'Usuario', 'old': '—', 'new': user.login or user.name},
                                {'label': 'Navegador', 'old': '—', 'new': (request.httprequest.user_agent.string or '')[:160]},
                            ],
                            retention_category='high_volume',
                            force_origin='user',
                            force_user=user,
                            no_merge=True,
                        )
            except Exception:
                pass
            return response


if Session is not None:
    class AuditSessionController(Session):

        @http.route()
        def logout(self, redirect='/odoo'):
            try:
                if request.session and request.session.uid:
                    user = request.env['res.users'].sudo().browse(request.session.uid).exists()
                    if user:
                        request.env['audit.log'].sudo()._log_event(
                            action_type='logout',
                            module_name='Acceso / Seguridad',
                            model_name='res.users',
                            res_id=user.id,
                            res_name=f"Cierre de sesión: {user.name}",
                            company_id=user.company_id.id,
                            rows=[
                                {'label': 'Usuario', 'old': 'Sesión activa', 'new': 'Sesión cerrada'},
                            ],
                            retention_category='high_volume',
                            force_origin='user',
                            force_user=user,
                            no_merge=True,
                        )
            except Exception:
                pass
            return super().logout(redirect=redirect)


def _log_export_action(raw_data, fmt):
    try:
        params = json.loads(raw_data) if isinstance(raw_data, str) else {}
        model_name = params.get('model', '')
        if model_name == 'audit.log':
            return
        ids = params.get('ids') or []
        fields_list = [f.get('label') or f.get('name', '') for f in (params.get('fields') or [])]
        rules_map = request.env['audit.rule']._get_active_rules_map()
        module_label = rules_map.get(model_name, {}).get('module_label', model_name or 'Exportación')
        count_txt = str(len(ids)) if ids else 'Filtro completo'
        request.env['audit.log'].sudo()._log_event(
            action_type='export',
            module_name=module_label,
            model_name=model_name,
            res_id=0,
            res_name=f"Exportación {fmt} ({model_name} - {count_txt} registros)",
            rows=[
                {'label': 'Formato', 'old': '—', 'new': fmt},
                {'label': 'Modelo', 'old': '—', 'new': model_name},
                {'label': 'Cantidad de registros', 'old': '—', 'new': count_txt},
                {'label': 'Campos exportados', 'old': '—', 'new': ", ".join(fields_list)[:200]},
            ],
            retention_category='high_volume',
            force_origin='user',
            no_merge=True,
        )
    except Exception:
        pass


if ExcelExport is not None:
    class AuditExcelExport(ExcelExport):

        @http.route()
        def index(self, data):
            _log_export_action(data, 'Excel (XLSX)')
            return super().index(data)


if CSVExport is not None:
    class AuditCSVExport(CSVExport):

        @http.route()
        def index(self, data):
            _log_export_action(data, 'CSV')
            return super().index(data)
