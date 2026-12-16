# -*- coding: utf-8 -*-
from odoo import models


class MailComposeAudit(models.TransientModel):
    _inherit = 'mail.compose.message'

    def _action_send_mail(self, auto_commit=False):
        AuditLog = self.env['audit.log']
        pre_logs = []
        try:
            _user, _uname, origin = AuditLog._detect_origin_and_user()
            cfg = self.env['audit.rule']._get_runtime_config()

            if origin == 'user' and cfg.get('enabled', True):
                rules_map = self.env['audit.rule']._get_active_rules_map()
                for wizard in self:
                    model_name = getattr(wizard, 'model', False) or ''
                    res_ids = []
                    if hasattr(wizard, '_evaluate_res_ids'):
                        res_ids = wizard._evaluate_res_ids() or []
                    elif getattr(wizard, 'res_id', False):
                        res_ids = [wizard.res_id]

                    doc_id = res_ids[0] if res_ids else 0
                    doc_name = getattr(wizard, 'record_name', False) or model_name or 'Correo directo'
                    if model_name and doc_id:
                        try:
                            rec = self.env[model_name].sudo().browse(doc_id).exists()
                            if rec:
                                doc_name = rec.display_name
                        except Exception:
                            pass

                    partner_ids = getattr(wizard, 'partner_ids', self.env['res.partner'])
                    attachment_ids = getattr(wizard, 'attachment_ids', self.env['ir.attachment'])
                    recipients = ", ".join(partner_ids.mapped('email') or partner_ids.mapped('name'))
                    attachments = ", ".join(attachment_ids.mapped('name')) or 'Sin adjuntos'
                    module_label = rules_map.get(model_name, {}).get('module_label', 'Correos')

                    rows = [
                        {'label': 'Destinatario(s)', 'old': '—', 'new': (recipients or '—')[:200]},
                        {'label': 'Asunto', 'old': '—', 'new': (getattr(wizard, 'subject', '') or 'Sin asunto')[:200]},
                        {'label': 'Documento', 'old': '—', 'new': str(doc_name)[:150]},
                        {'label': 'Adjuntos', 'old': '—', 'new': attachments[:200]},
                    ]
                    pre_logs.append({
                        'module_name': module_label,
                        'model_name': model_name,
                        'res_id': doc_id,
                        'res_name': f"{doc_name} -> {recipients[:60]}" if recipients else str(doc_name),
                        'rows': rows,
                    })
        except Exception:
            pre_logs = []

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
