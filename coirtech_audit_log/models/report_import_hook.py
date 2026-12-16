# -*- coding: utf-8 -*-
from odoo import models


INTERMEDIATE_MRP_MODELS = (
    'stock.move',
    'stock.move.line',
    'mrp.workorder',
    'stock.picking',
    'stock.lot',
    'stock.quant',
    'stock.quant.package',
)


class IrActionsReportAudit(models.Model):
    _inherit = 'ir.actions.report'

    def _normalize_doc_ids(self, raw_ids, model_name='', data=None):
        """Convierte cualquier formato de res_ids / docids en una lista limpia de enteros."""
        if isinstance(raw_ids, int):
            return [raw_ids] if raw_ids else []
        if isinstance(raw_ids, (list, tuple, set)):
            return [int(x) for x in raw_ids if isinstance(x, int) or (isinstance(x, str) and x.isdigit())]
        if hasattr(raw_ids, 'ids'):
            return list(raw_ids.ids)

        # Respaldo desde data o context cuando se imprime mediante un wizard
        if isinstance(data, dict):
            for key in ('docids', 'ids', 'active_ids'):
                val = data.get(key)
                if isinstance(val, (list, tuple)):
                    parsed = [int(x) for x in val if isinstance(x, int) or (isinstance(x, str) and x.isdigit())]
                    if parsed:
                        return parsed
            ctx = data.get('context') or {}
            if ctx.get('active_model') == model_name and ctx.get('active_ids'):
                return [int(x) for x in ctx['active_ids'] if isinstance(x, int)]

        if self.env.context.get('active_model') == model_name:
            if self.env.context.get('active_ids'):
                return [int(x) for x in self.env.context['active_ids'] if isinstance(x, int)]
            if isinstance(self.env.context.get('active_id'), int):
                return [self.env.context['active_id']]
        return []

    def _is_qr_report(self, report, report_ref, model_name='', data=None):
        """Detecta si el reporte impreso corresponde a una etiqueta o código QR."""
        candidates = [
            report.name or '',
            report.report_name or '',
            getattr(report, 'report_file', '') or '',
            str(report_ref or ''),
            model_name or '',
        ]
        joined = " ".join(candidates).lower()
        if 'qr' in joined:
            return True
        if isinstance(data, dict):
            btype = str(data.get('barcode_type') or data.get('print_format') or '').lower()
            if 'qr' in btype:
                return True
        return False

    def _extract_mos_from_lot_records(self, lot_recs):
        """Busca la Orden de Fabricación que produjo o utilizó determinados lotes/series."""
        MrpProduction = self.env['mrp.production'].sudo()
        found = MrpProduction.browse()
        if not lot_recs:
            return found

        lot_ids = lot_recs.ids
        if 'lot_producing_id' in MrpProduction._fields:
            found |= MrpProduction.search([('lot_producing_id', 'in', lot_ids)], limit=10)
        if 'lot_producing_ids' in MrpProduction._fields:
            found |= MrpProduction.search([('lot_producing_ids', 'in', lot_ids)], limit=10)

        if not found and 'stock.move.line' in self.env:
            mls = self.env['stock.move.line'].sudo().search([('lot_id', 'in', lot_ids)], limit=20)
            if 'production_id' in mls._fields:
                found |= mls.mapped('production_id')
            if 'move_id' in mls._fields:
                moves = mls.mapped('move_id')
                if 'production_id' in moves._fields:
                    found |= moves.mapped('production_id')
        return found

    def _extract_mos_from_records(self, records, depth=0):
        """Extrae registros mrp.production desde cualquier modelo estándar o personalizado."""
        MrpProduction = self.env['mrp.production'].sudo()
        found = MrpProduction.browse()
        if not records or depth > 1:
            return found

        records = records.sudo()
        if records._name == 'mrp.production':
            return records

        if records._name == 'stock.lot':
            found |= self._extract_mos_from_lot_records(records)

        # 1. Cualquier campo relacional directo hacia mrp.production (estándar o módulo QR personalizado)
        for fname, field in records._fields.items():
            if field.type in ('many2one', 'one2many', 'many2many') and getattr(field, 'comodel_name', None) == 'mrp.production':
                try:
                    # En movimientos de inventario priorizar la orden producida sobre consumo si existen ambas
                    found |= records.mapped(fname)
                except Exception:
                    pass

        # 2. Salto intermedio (ej. wizard product.label.layout -> move_ids / move_line_ids / lot_ids -> mrp.production)
        if not found and depth == 0:
            for fname, field in records._fields.items():
                if field.type in ('many2one', 'one2many', 'many2many') and getattr(field, 'comodel_name', None) in INTERMEDIATE_MRP_MODELS:
                    try:
                        sub_recs = records.mapped(fname)[:30]
                        if sub_recs:
                            found |= self._extract_mos_from_records(sub_recs, depth=1)
                    except Exception:
                        pass

        # 3. Referencia por texto en campo origin / referencia (ej. 'WH/MO/00125')
        if not found:
            for char_field in ('origin', 'mo_name', 'production_name', 'ref'):
                if char_field in records._fields:
                    try:
                        vals = [
                            v.strip() for v in records.mapped(char_field)
                            if isinstance(v, str) and v.strip()
                        ]
                        if vals:
                            found |= MrpProduction.search([('name', 'in', vals[:15])], limit=10)
                    except Exception:
                        pass

        return found

    def _resolve_manufacturing_orders(self, model_name, id_list, data=None):
        """Rastrea la(s) Orden(es) de Fabricación asociadas a la impresión (directa, por lote o por wizard)."""
        if 'mrp.production' not in self.env:
            return self.env['audit.log'].browse(), []

        MrpProduction = self.env['mrp.production'].sudo()
        found_mos = MrpProduction.browse()
        extra_lots = []

        # A. Desde los registros impresos directamente
        if model_name and model_name in self.env and id_list:
            recs = self.env[model_name].sudo().browse(id_list).exists()
            if model_name == 'stock.lot':
                extra_lots.extend(recs.mapped('display_name'))
            elif 'lot_id' in recs._fields:
                extra_lots.extend(recs.mapped('lot_id.display_name'))
            found_mos |= self._extract_mos_from_records(recs)

        # B. Desde el contexto de ejecución y diccionario data del wizard
        dict_sources = [self.env.context]
        if isinstance(data, dict):
            dict_sources.append(data)
            if isinstance(data.get('context'), dict):
                dict_sources.append(data['context'])
            if isinstance(data.get('form'), dict):
                dict_sources.append(data['form'])

        for src in dict_sources:
            if not isinstance(src, dict):
                continue

            # active_model + active_ids / active_id
            act_model = src.get('active_model')
            act_ids = src.get('active_ids') or ([src['active_id']] if src.get('active_id') else [])
            act_ids = [int(x) for x in act_ids if isinstance(x, int) or (isinstance(x, str) and x.isdigit())]
            if act_model and act_model in self.env and act_ids:
                act_recs = self.env[act_model].sudo().browse(act_ids).exists()
                if act_model == 'stock.lot':
                    extra_lots.extend(act_recs.mapped('display_name'))
                found_mos |= self._extract_mos_from_records(act_recs)

            # Claves directas de ID de orden de fabricación
            for mo_key in ('production_id', 'mrp_production_id', 'mo_id', 'default_production_id'):
                val = src.get(mo_key)
                mo_id = val[0] if isinstance(val, (list, tuple)) and val else val
                if isinstance(mo_id, int) and mo_id > 0:
                    found_mos |= MrpProduction.browse(mo_id).exists()

            for mos_key in ('production_ids', 'mrp_production_ids', 'mo_ids'):
                val = src.get(mos_key)
                if isinstance(val, (list, tuple)):
                    clean_ids = [int(x) for x in val if isinstance(x, int)]
                    if clean_ids:
                        found_mos |= MrpProduction.browse(clean_ids).exists()

            # Listas intermedias comunes en wizards de etiquetas/QR (move_ids, move_line_ids, lot_ids)
            for rel_key, rel_model in (
                ('move_ids', 'stock.move'),
                ('move_line_ids', 'stock.move.line'),
                ('lot_ids', 'stock.lot'),
            ):
                val = src.get(rel_key)
                if isinstance(val, (list, tuple)) and rel_model in self.env:
                    clean_ids = [int(x) for x in val if isinstance(x, int)]
                    if clean_ids:
                        rel_recs = self.env[rel_model].sudo().browse(clean_ids).exists()
                        if rel_model == 'stock.lot':
                            extra_lots.extend(rel_recs.mapped('display_name'))
                        found_mos |= self._extract_mos_from_records(rel_recs)

        return found_mos, [l for l in dict.fromkeys(extra_lots) if l]

    def _log_report_print(self, report_ref, raw_ids=None, data=None):
        try:
            report = self._get_report(report_ref)
            model_name = report.model or ''
            if model_name == 'audit.log':
                return

            AuditLog = self.env['audit.log']
            _user, _uname, origin = AuditLog._detect_origin_and_user()
            if origin != 'user':
                return

            id_list = self._normalize_doc_ids(raw_ids, model_name=model_name, data=data)
            first_id = id_list[0] if id_list else 0
            is_qr = self._is_qr_report(report, report_ref, model_name=model_name, data=data)
            action_code = 'print_qr' if is_qr else 'print'

            rules_map = self.env['audit.rule']._get_active_rules_map()
            found_mos, extra_lots = self._resolve_manufacturing_orders(model_name, id_list, data=data)

            report_title = report.name or str(report_ref)
            rec = False
            is_transient_rec = False
            if model_name and model_name in self.env and first_id:
                ModelObj = self.env[model_name].sudo()
                is_transient_rec = bool(getattr(ModelObj, '_transient', False))
                rec = ModelObj.browse(first_id).exists()

            rows = []
            company_id = False

            if found_mos:
                mo_names = ", ".join(found_mos.mapped('display_name'))[:140]
                module_label = rules_map.get('mrp.production', {}).get('module_label', 'Fabricación')
                target_model = 'mrp.production'
                target_res_id = found_mos[0].id
                if 'company_id' in found_mos._fields and found_mos[0].company_id:
                    company_id = found_mos[0].company_id.id

                # Si se imprimió un sub-registro específico (ej. un lote o tarima) distinto de la OF y no es un wizard temporal
                sub_label = ''
                if rec and not is_transient_rec and model_name != 'mrp.production':
                    dname = rec.display_name or ''
                    if dname and dname not in mo_names and not dname.startswith(f"{model_name},"):
                        sub_label = f" | {dname}"

                if is_qr:
                    doc_label = f"QR - OF: {mo_names}{sub_label} ({report_title})"
                else:
                    doc_label = f"OF: {mo_names}{sub_label} ({report_title})"

                rows.append({'label': 'Orden de fabricación', 'old': '—', 'new': mo_names})

                if 'product_id' in found_mos._fields:
                    prod_names = ", ".join(dict.fromkeys(
                        p.display_name for p in found_mos.mapped('product_id') if p
                    ))
                    if prod_names:
                        rows.append({'label': 'Producto', 'old': '—', 'new': prod_names[:200]})

                # Lotes de la orden de fabricación o del QR impreso
                mo_lots = list(extra_lots)
                if 'lot_producing_id' in found_mos._fields:
                    mo_lots.extend(l.display_name for l in found_mos.mapped('lot_producing_id') if l)
                if 'lot_producing_ids' in found_mos._fields:
                    mo_lots.extend(l.display_name for l in found_mos.mapped('lot_producing_ids') if l)
                clean_lots = ", ".join(dict.fromkeys(l for l in mo_lots if l))
                if clean_lots:
                    rows.append({'label': 'Lote / Serie', 'old': '—', 'new': clean_lots[:200]})
            else:
                module_label = rules_map.get(model_name, {}).get('module_label', 'Reportes QR' if is_qr else 'Reportes PDF')
                target_model = model_name
                target_res_id = first_id
                if rec and not is_transient_rec:
                    doc_label = f"{rec.display_name} ({report_title})"
                    if 'company_id' in rec._fields and rec.company_id:
                        company_id = rec.company_id.id
                else:
                    doc_label = report_title

            rows.append({
                'label': 'Reporte QR' if is_qr else 'Reporte PDF',
                'old': '—',
                'new': report_title,
            })
            rows.append({
                'label': 'Registros incluidos',
                'old': '—',
                'new': str(len(id_list) if id_list else 1),
            })

            AuditLog._log_event(
                action_type=action_code,
                module_name=module_label,
                model_name=target_model,
                res_id=target_res_id,
                res_name=doc_label,
                company_id=company_id,
                rows=rows,
                retention_category='high_volume',
            )
        except Exception:
            pass

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        res = super(
            IrActionsReportAudit,
            self.with_context(_coirtech_skip_html_report_log=True)
        )._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
        self._log_report_print(report_ref, raw_ids=res_ids, data=data)
        return res

    def _render_qweb_text(self, report_ref, docids, data=None):
        """Captura también impresiones QR/etiquetas en formato ZPL directo a impresora térmica."""
        res = super()._render_qweb_text(report_ref, docids, data=data)
        self._log_report_print(report_ref, raw_ids=docids, data=data)
        return res

    def _render_qweb_html(self, report_ref, docids, data=None):
        """Captura reportes QR configurados como HTML directo para imprimir desde navegador."""
        res = super()._render_qweb_html(report_ref, docids, data=data)
        if not self.env.context.get('_coirtech_skip_html_report_log'):
            try:
                report = self._get_report(report_ref)
                if report.report_type == 'qweb-html':
                    self._log_report_print(report_ref, raw_ids=docids, data=data)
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
