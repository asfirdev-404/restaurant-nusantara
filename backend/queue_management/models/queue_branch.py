from odoo import models, fields

class QueueBranch(models.Model):
    _name = 'queue.branch'
    _description = 'Branch/Location for Queue'
    _rec_name = 'name'

    name = fields.Char(
        string='Branch Name',
        required=True,
        help='Nama cabang/lokasi'
    )
    
    code = fields.Char(
        string='Branch Code',
        required=True,
        help='Kode cabang (contoh: JKT, BDG, SBY)'
    )
    
    address = fields.Text(
        string='Address'
    )
    
    group_prefix = fields.Char(
        string='Group Prefix',
        default='A',
        help='Prefix untuk grouping (A, B, C, D)'
    )
    
    active = fields.Boolean(
        default=True
    )
    
    ticket_count = fields.Integer(
        string='Total Tickets',
        compute='_compute_ticket_count'
    )
    
    def _compute_ticket_count(self):
        for branch in self:
            branch.ticket_count = self.env['queue.ticket'].search_count([
                ('branch_id', '=', branch.id)
            ])