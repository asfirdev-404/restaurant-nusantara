from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import timedelta


class QueueTicket(models.Model):
    _name = 'queue.ticket'
    _description = 'Queue Ticket Management'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'queue_number'
    _order = 'create_date asc'

    # ================= BASIC FIELDS =================

    queue_number = fields.Char(
        string='Queue Number',
        readonly=True,
        default='New',
        copy=False,
        tracking=True
    )

    branch_id = fields.Many2one(
        'queue.branch',
        string='Branch',
        required=True,
        tracking=True
    )

    customer_name = fields.Char(
        string='Customer Name',
        required=True,
        tracking=True
    )

    customer_phone = fields.Char(string='Phone Number')

    # ✅ REPLACED FIELD
    special_request = fields.Text(
        string='Special Request',
        help='Permintaan khusus (misal: kursi bayi, alergi seafood, dekat jendela, dll)'
    )

    state = fields.Selection([
        ('waiting', 'Waiting'),
        ('in_progress', 'In Progress'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled'),
    ], default='waiting', tracking=True)

    # ================= TABLE SELECTION =================

    party_size = fields.Selection([
        ('2', '2 Orang'),
        ('4', '4 Orang'),
        ('8', '8 Orang'),
    ], string='Party Size', required=True, default='2')
    
    # ========== TAMBAH INI ========== 
    duration_hours = fields.Selection([
        ('1', '1 Jam'),
        ('2', '2 Jam'),
    ], string='Duration', required=True, default='2', help='Estimasi durasi makan')
    # ========== END TAMBAH ========== 
    
    table_preference = fields.Selection([
        ('regular', 'Regular'),
        ('vip', 'VIP'),
    ], string='Table Preference', default='regular')
    
    # ========== TAMBAH INI ========== 
    table_id = fields.Many2one('restaurant.table', string='Assigned Table', readonly=True)
    # ========== END TAMBAH ========== 
    
    special_request = fields.Text(string='Special Request', help='Permintaan khusus')

    # ================= QUEUE MANAGEMENT =================

    queue_position = fields.Integer(
        compute='_compute_queue_position',
        store=True
    )

    estimated_wait_time = fields.Float(
        compute='_compute_estimated_wait_time',
        store=True
    )

    timeout_minutes = fields.Integer(default=15)

    called_time = fields.Datetime()
    arrived_time = fields.Datetime()

    is_timeout = fields.Boolean(
        compute='_compute_is_timeout',
        store=True
    )

    start_time = fields.Datetime(readonly=True)
    end_time = fields.Datetime(readonly=True)

    processing_time = fields.Float(
        compute='_compute_processing_time',
        store=True
    )

    # ================= COMPUTED =================

    @api.depends('branch_id', 'state', 'create_date')
    def _compute_queue_position(self):
        for ticket in self:
            if ticket.state == 'waiting' and ticket.branch_id:
                ticket.queue_position = self.search_count([
                    ('branch_id', '=', ticket.branch_id.id),
                    ('state', '=', 'waiting'),
                    ('create_date', '<', ticket.create_date),
                ]) + 1
            else:
                ticket.queue_position = 0

    @api.depends('queue_position', 'state')
    def _compute_estimated_wait_time(self):
        for ticket in self:
            ticket.estimated_wait_time = (
                ticket.queue_position * 20
                if ticket.state == 'waiting'
                else 0.0
            )

    @api.depends('called_time', 'arrived_time', 'timeout_minutes', 'state')
    def _compute_is_timeout(self):
        now = fields.Datetime.now()
        for ticket in self:
            if (
                ticket.called_time
                and not ticket.arrived_time
                and ticket.state == 'in_progress'
            ):
                limit = ticket.called_time + timedelta(minutes=ticket.timeout_minutes)
                ticket.is_timeout = now > limit
            else:
                ticket.is_timeout = False

    # ================= VALIDATIONS =================

    @api.constrains('table_id', 'state')
    def _check_table_occupied(self):
        """Validasi: Meja tidak boleh occupied oleh 2 queue sekaligus"""
        for ticket in self:
            if ticket.table_id and ticket.state == 'in_progress':
                other_queue = self.search([
                    ('id', '!=', ticket.id),
                    ('table_id', '=', ticket.table_id.id),
                    ('state', '=', 'in_progress'),
                ], limit=1)

                if other_queue:
                    raise ValidationError(
                        f"❌ Meja Conflict!\n\n"
                        f"Meja '{ticket.table_id.name}' sedang dipakai:\n"
                        f"• Queue lain: {other_queue.queue_number} ({other_queue.customer_name})\n\n"
                        f"Silakan pilih meja lain atau tunggu hingga kosong."
                    )

    @api.depends('start_time', 'end_time')
    def _compute_processing_time(self):
        for ticket in self:
            if ticket.start_time and ticket.end_time:
                delta = ticket.end_time - ticket.start_time
                ticket.processing_time = delta.total_seconds() / 60
            else:
                ticket.processing_time = 0.0

    # ================= CREATE =================

    @api.model
    def create(self, vals):
        if vals.get('queue_number', 'New') == 'New':
            today = fields.Date.today().strftime('%Y%m%d')
            branch = self.env['queue.branch'].browse(vals.get('branch_id'))

            last = self.search([
                ('branch_id', '=', branch.id),
                ('create_date', '>=', fields.Date.today()),
            ], order='queue_number desc', limit=1)

            num = int(last.queue_number.split('-')[2]) + 1 if last else 1
            vals['queue_number'] = f"{branch.code}-{num:03d}-{today}"

        return super().create(vals)

    # ================= ACTIONS =================

    def action_start_processing(self):
        for ticket in self:
            if ticket.state != 'waiting':
                raise ValidationError("Queue tidak dalam status waiting!")

            if not ticket.table_id:
                # 🔒 LOCK before searching tables
                self.env.cr.execute("LOCK TABLE restaurant_table IN SHARE MODE")

                tables = self.env['restaurant.table'].search([
                    ('table_type', '=', ticket.table_preference),
                    ('capacity', '=', ticket.party_size),
                    ('status', '=', 'available'),
                    ('active', '=', True),
                ], limit=1)

                if not tables:
                    raise ValidationError(
                        f"❌ Tidak ada meja tersedia!\n"
                        f"Tipe: {ticket.table_preference}\n"
                        f"Kapasitas: {ticket.party_size} orang\n\n"
                        f"Semua meja sedang penuh. Silakan tunggu."
                    )

                ticket.table_id = tables[0]

            # 🔒 LOCK selected table (anti race condition)
            self.env.cr.execute(
                "SELECT id FROM restaurant_table WHERE id = %s FOR UPDATE NOWAIT",
                [ticket.table_id.id]
            )

            # Re-check double assignment
            ticket._check_table_occupied()

            ticket.table_id.status = 'occupied'
            ticket.write({
                'state': 'in_progress',
                'called_time': fields.Datetime.now(),
                'start_time': fields.Datetime.now(),
            })

    def action_customer_arrived(self):
        for ticket in self:
            if ticket.is_timeout:
                raise ValidationError("Customer sudah timeout!")
            ticket.arrived_time = fields.Datetime.now()

    def action_mark_done(self):
        for ticket in self:
            if ticket.table_id:
                ticket.table_id.status = 'available'

            ticket.write({
                'state': 'done',
                'end_time': fields.Datetime.now(),
            })

    def action_timeout(self):
        for ticket in self:
            if ticket.table_id:
                ticket.table_id.status = 'available'
            ticket.state = 'cancelled'

    # ================= CRON =================

    def _cron_check_timeout_queues(self):
        queues = self.search([
            ('state', '=', 'in_progress'),
            ('called_time', '!=', False),
        ])

        for q in queues:
            if q.is_timeout:
                q.action_timeout()
