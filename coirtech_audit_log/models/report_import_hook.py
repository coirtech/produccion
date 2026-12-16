# -*- coding: utf-8 -*-
from odoo import models


class IrActionsReportAudit(models.Model):
    _inherit = 'ir.actions.report'

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        res = super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
        try:
            report = self._get_report(report_ref)
            model_name = report.model or ''
            if model_name == 'audit.log':
                return res
            AuditLog = self.env['audit.log']
            _user, _uname, origin = AuditLog._detect_origin_and_user()
            if origin == 'user':
                rules_map = self.env['audit.rule']._get_active_rules_map()
                module_label = rules_map.get(model_name, {}).get('module_label', 'Reportes PDF')
                doc_label = report.name or str(report_ref)
                first_id = res_ids[0] if isinstance(res_ids, (list, tuple)) and res_ids else 0
                if model_name and first_id:
                    rec = self.env[model_name].sudo().browse(first_id).exists()
                    if rec:
                        doc_label = f"{rec.display_name} ({report.name})"
                rows = [
                    {'label': 'Reporte PDF', 'old': '—', 'new': report.name or str(report_ref)},
                    {'label': 'Registros incluidos', 'old': '—', 'new': str(len(res_ids) if res_ids else 1)},
                ]
                AuditLog._log_event(
                    action_type='print',
                    module_name=module_label,
                    model_name=model_name,
                    res_id=first_id,
                    res_name=doc_label,
                    rows=rows,
                    retention_category='high_volume',
                )
        except Exception:
            pass
        return res


class BaseImportAudit(models.TransientModel):
    _inherit = 'base_import.import'

    def execute_import(self, fields, columns, options, dryrun=False):
        res = super().execute_import(fields, columns, options, dryrun=dryrun)
        if not dryrun and not res.get('messages'):
            try:
                ids = res.get('ids') or []
                rules_map = self.env['audit.rule']._get_active_rules_map()
                module_label = rules_map.get(self.res_model, {}).get('module_label', self.res_model or 'Importación')
                rows = [
                    {'label': 'Archivo importado', 'old': '—', 'new': self.file_name or 'Archivo'},
                    {'label': 'Registros importados', 'old': '—', 'new': str(len(ids))},
                    {'label': 'Columnas', 'old': '—', 'new': ", ".join(f for f in fields if f)[:200]},
                ]
                self.env['audit.log']._log_event(
                    action_type='import',
                    module_name=module_label,
                    model_name=self.res_model,
                    res_id=0,
                    res_name=f"Importación ({len(ids)} registros) - {self.file_name or ''}",
                    rows=rows,
                    retention_category='standard',
                )
            except Exception:
                pass
        return res
