# -*- coding: utf-8 -*-
from odoo import models


class MailComposeAudit(models.TransientModel):
    _inherit = 'mail.compose.message'

    def _action_send_mail(self, auto_commit=False):
        AuditLog = self.env['audit.log']
        _user, _uname, origin = AuditLog._detect_origin_and_user()
        cfg = self.env['audit.rule']._get_runtime_config()

        pre_logs = []
        if origin == 'user' and cfg.get('enabled', True):
            rules_map = self.env['audit.rule']._get_active_rules_map()
            for wizard in self:
                model_name = wizard.model or ''
                res_ids = wizard._evaluate_res_ids() if hasattr(wizard, '_evaluate_res_ids') else (
                    [wizard.res_id] if getattr(wizard, 'res_id', False) else []
                )
                doc_id = res_ids[0] if res_ids else 0
                doc_name = wizard.record_name or model_name or 'Correo directo'
                if model_name and doc_id:
                    try:
                        rec = self.env[model_name].sudo().browse(doc_id).exists()
                        if rec:
                            doc_name = rec.display_name
                    except Exception:
                        pass

                recipients = ", ".join(wizard.partner_ids.mapped('email') or wizard.partner_ids.mapped('name'))
                attachments = ", ".join(wizard.attachment_ids.mapped('name')) or 'Sin adjuntos'
                module_label = rules_map.get(model_name, {}).get('module_label', 'Correos')

                rows = [
                    {'label': 'Destinatario(s)', 'old': '—', 'new': (recipients or '—')[:200]},
                    {'label': 'Asunto', 'old': '—', 'new': (wizard.subject or 'Sin asunto')[:200]},
                    {'label': 'Documento', 'old': '—', 'new': doc_name[:150]},
                    {'label': 'Adjuntos', 'old': '—', 'new': attachments[:200]},
                ]
                pre_logs.append({
                    'module_name': module_label,
                    'model_name': model_name,
                    'res_id': doc_id,
                    'res_name': f"{doc_name} -> {recipients[:60]}" if recipients else doc_name,
                    'rows': rows,
                })

        res = super()._action_send_mail(auto_commit=auto_commit)

        for item in pre_logs:
            AuditLog._log_event(
                action_type='send_email',
                module_name=item['module_name'],
                model_name=item['model_name'],
                res_id=item['res_id'],
                res_name=item['res_name'],
                rows=item['rows'],
                retention_category='standard',
            )
        return res
