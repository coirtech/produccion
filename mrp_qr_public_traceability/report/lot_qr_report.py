from odoo import api, models


class ReportLotQrLabelDoc(models.AbstractModel):
    _name = 'report.mrp_qr_public_traceability.report_lot_qr_label_doc'
    _description = 'Reporte PDF Etiqueta QR de Trazabilidad (76x48mm)'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        if not docids:
            docids = (
                data.get('lot_ids')
                or data.get('docids')
                or (data.get('context') or {}).get('active_ids')
                or self.env.context.get('active_ids')
                or []
            )
        docs = self.env['stock.lot'].sudo().browse(docids).exists()

        is_bulto = bool(data.get('qr_bulto_mode') or self.env.context.get('qr_bulto_mode'))
        bulto_count = int(data.get('qr_bulto_count') or self.env.context.get('qr_bulto_count') or 1)
        bulto_qty = float(data.get('qr_bulto_qty') or self.env.context.get('qr_bulto_qty') or 0.0)

        labels = []
        for lot in docs:
            lot._ensure_qr_token()
            trace_info = lot._get_public_traceability_data()
            if is_bulto and bulto_count > 0 and bulto_qty > 0:
                qty_str = lot._format_qty(bulto_qty)
                _, shared_b64 = lot._get_bulto_qr_url_and_b64(bulto_qty, 0, 0)
                for _ in range(bulto_count):
                    labels.append({
                        'lot': lot,
                        'trace_info': trace_info,
                        'qty_display': qty_str,
                        'qr_b64': shared_b64,
                    })
            else:
                labels.append({
                    'lot': lot,
                    'trace_info': trace_info,
                    'qty_display': trace_info['produced_qty_str'],
                    'qr_b64': lot.qr_code_base64,
                })

        return {
            'doc_ids': docs.ids,
            'doc_model': 'stock.lot',
            'docs': docs,
            'labels': labels,
        }
