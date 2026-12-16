import re
from odoo import models

TITLE_PATTERNS = [
    re.compile(
        r'Nota[\s\xa0]+de[\s\xa0]+recepci(?:ó|o|&oacute;|&#243;|&#xf3;)n[\s\xa0]+de[\s\xa0]+bienes',
        re.IGNORECASE,
    ),
    re.compile(
        r'Goods[\s\xa0]+Receipt[\s\xa0]+Note',
        re.IGNORECASE,
    ),
]


def _replace_receipt_title(text):
    for pattern in TITLE_PATTERNS:
        text = pattern.sub('Nota de recepción de Materiales', text)
    return text


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _render_qweb_html(self, report_ref, docids, data=None):
        html, report_type = super()._render_qweb_html(report_ref, docids, data=data)
        if not html:
            return html, report_type

        is_bytes = isinstance(html, bytes)
        html_str = html.decode('utf-8') if is_bytes else html

        if 'truck-reception-materials-marker' not in html_str:
            return html, report_type

        all_incoming_truck = False
        if docids:
            report = self._get_report(report_ref)
            if report.model == 'stock.picking':
                pickings = self.env['stock.picking'].sudo().browse(docids).exists()
                if pickings and all(
                    p.show_truck_info_pdf and p.picking_type_code == 'incoming'
                    for p in pickings
                ):
                    all_incoming_truck = True

        if all_incoming_truck or (docids and len(docids) == 1):
            html_str = _replace_receipt_title(html_str)
        else:
            chunks = re.split(r'(<div[^>]+class="[^"]*\bheader\b[^"]*"[^>]*>)', html_str)
            if len(chunks) > 1:
                for idx in range(1, len(chunks), 2):
                    if idx + 1 < len(chunks) and 'truck-reception-materials-marker' in chunks[idx + 1]:
                        chunks[idx + 1] = _replace_receipt_title(chunks[idx + 1])
                html_str = ''.join(chunks)
            else:
                html_str = _replace_receipt_title(html_str)

        return (html_str.encode('utf-8') if is_bytes else html_str), report_type
