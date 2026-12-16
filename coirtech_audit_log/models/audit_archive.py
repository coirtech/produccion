# -*- coding: utf-8 -*-
from odoo import fields, models


class AuditArchive(models.Model):
    _name = 'audit.archive'
    _description = 'Archivo Histórico Comprimido de Auditoría'
    _order = 'create_date desc'

    name = fields.Char(string='Archivo', required=True, readonly=True)
    create_date = fields.Datetime(string='Fecha de respaldo', readonly=True)
    company_id = fields.Many2one('res.company', string='Empresa', readonly=True)
    records_count = fields.Integer(string='Movimientos archivados', readonly=True)
    date_from = fields.Datetime(string='Desde', readonly=True)
    date_to = fields.Datetime(string='Hasta', readonly=True)
    file_data = fields.Binary(string='Archivo (.csv.gz)', readonly=True, attachment=True)
