from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import timedelta, datetime


class Reservation(models.Model):
    _name = 'reservation.booking'
    _description = 'Restaurant Table Reservation'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'reference'

    # ================= BASIC INFO =================

    reference = fields.Char(
        string='Reservation Number',
        required=True,
        readonly=True,
        default='New',
        tracking=True
    )

    customer_id = fields.Many2one(
        'res.partner',
        string='Customer',
        required=True,
        tracking=True
    )

    # ========== TAMBAH INI ========== 
    branch_id = fields.Many2one(
        'queue.branch', 
        string='Branch', 
        required=False, 
        tracking=True
    )
    # ========== END TAMBAH ========== 

    customer_phone = fields.Char(
        related='customer_id.phone',
        readonly=True
    )

    customer_email = fields.Char(
        related='customer_id.email',
        readonly=True
    )

    booking_date = fields.Datetime(
        string='Booking Date & Time',
        required=True,
        tracking=True,
        help='Tanggal dan jam booking (minimal H-1)'
    )

    # ================= TABLE =================

    table_type = fields.Selection([
        ('regular', 'Regular'),
        ('vip', 'VIP'),
    ], default='regular', required=True, tracking=True)

    party_size = fields.Selection([
        ('2', '2 Orang'),
        ('4', '4 Orang'),
        ('8', '8 Orang'),
    ], default='2', required=True, tracking=True)

    table_id = fields.Many2one(
        'restaurant.table',
        string='Assigned Table',
        tracking=True,
        domain="[('table_type', '=', table_type), ('capacity', '=', party_size)]"
    )

    # ================= PRICING =================

    deposit_amount = fields.Float(
        compute='_compute_pricing',
        store=True
    )

    minimum_charge = fields.Float(
        compute='_compute_pricing',
        store=True
    )

    payment_status = fields.Selection([
        ('unpaid', 'Unpaid'),
        ('partial', 'Partial (Deposit Paid)'),
        ('paid', 'Fully Paid'),
    ], default='unpaid', tracking=True)

    # ================= TIME =================

    duration_hours = fields.Float(
        default=2.0,
        help='Durasi penggunaan meja'
    )

    end_time = fields.Datetime(
        compute='_compute_end_time',
        store=True
    )

    timeout_minutes = fields.Integer(
        default=15
    )

    actual_arrival_time = fields.Datetime(readonly=True)

    is_late = fields.Boolean(
        compute='_compute_is_late',
        store=True
    )

    notes = fields.Text()

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('in_progress', 'In Progress'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled'),
        ('no_show', 'No Show'),
    ], default='draft', tracking=True)

    # ================= COMPUTED =================

    @api.depends('table_id')
    def _compute_pricing(self):
        for record in self:
            if record.table_id:
                record.deposit_amount = record.table_id.deposit_amount
                record.minimum_charge = record.table_id.minimum_charge
            else:
                record.deposit_amount = 0
                record.minimum_charge = 0

    @api.depends('booking_date', 'duration_hours')
    def _compute_end_time(self):
        for record in self:
            if record.booking_date:
                record.end_time = record.booking_date + timedelta(hours=record.duration_hours)
            else:
                record.end_time = False

    @api.depends('booking_date', 'actual_arrival_time', 'timeout_minutes')
    def _compute_is_late(self):
        for record in self:
            if record.actual_arrival_time and record.booking_date:
                limit = record.booking_date + timedelta(minutes=record.timeout_minutes)
                record.is_late = record.actual_arrival_time > limit
            else:
                record.is_late = False

    # ================= VALIDATIONS =================

    @api.constrains('booking_date')
    def _check_booking_date_h_minus_1(self):
        for record in self:
            if record.booking_date:
                today_end = datetime.now().replace(hour=23, minute=59, second=59)
                if record.booking_date <= today_end:
                    raise ValidationError(
                        "❌ Booking harus minimal H-1!\n"
                        "Untuk hari ini gunakan sistem Walk-in."
                    )

    @api.constrains('table_id', 'booking_date', 'state')
    def _check_table_availability(self):
        for record in self:
            if record.table_id and record.booking_date and record.state in ['confirmed', 'in_progress']:
                end_time = record.booking_date + timedelta(hours=record.duration_hours)

                overlapping = self.search([
                    ('id', '!=', record.id),
                    ('table_id', '=', record.table_id.id),
                    ('state', 'in', ['confirmed', 'in_progress']),
                ])

                for other in overlapping:
                    other_end = other.booking_date + timedelta(hours=other.duration_hours)
                    if record.booking_date < other_end and end_time > other.booking_date:
                        raise ValidationError(
                            f"❌ Table Conflict!\n\n"
                            f"Meja '{record.table_id.name}' sudah dibooking:\n"
                            f"• Existing: {other.booking_date} - {other_end} ({other.reference})\n"
                            f"• Your booking: {record.booking_date} - {end_time}"
                        )

    @api.constrains('booking_date', 'duration_hours')
    def _check_operating_hours(self):
        for record in self:
            if not record.booking_date:
                continue

            end_time = record.booking_date + timedelta(hours=record.duration_hours)

            if record.booking_date.hour < 8:
                raise ValidationError("❌ Restoran buka jam 08:00")

            if record.booking_date.hour >= 22:
                raise ValidationError("❌ Restoran tutup jam 22:00")

            if end_time.hour > 22 or (end_time.hour == 22 and end_time.minute > 0):
                raise ValidationError(
                    "❌ Waktu makan melebihi jam tutup (22:00)"
                )

    # ================= CRUD =================

    @api.model
    def create(self, vals):
        if vals.get('reference') == 'New':
            vals['reference'] = self.env['ir.sequence'].next_by_code(
                'reservation.booking'
            ) or 'New'
        return super().create(vals)

    # ================= ACTIONS =================

    def action_confirm(self):
        for record in self:
            if record.payment_status == 'unpaid':
                raise ValidationError("❌ Deposit belum dibayar!")

            if record.table_id:
                self.env.cr.execute(
                    "SELECT id FROM restaurant_table WHERE id=%s FOR UPDATE NOWAIT",
                    [record.table_id.id]
                )

            if not record.table_id:
                tables = self.env['restaurant.table'].get_available_tables(
                    record.table_type,
                    record.party_size,
                    record.booking_date
                )

                if not tables:
                    raise ValidationError("❌ Tidak ada meja tersedia!")

                record.table_id = tables[0]

            record._check_table_availability()

            record.table_id.status = 'reserved'
            record.state = 'confirmed'

            record.message_post(
                body=f"✅ Booking confirmed: {record.table_id.name}"
            )

    def action_mark_paid_deposit(self):
        self.payment_status = 'partial'

    def action_mark_paid_full(self):
        self.payment_status = 'paid'

    def action_customer_arrived(self):
        for record in self:
            record.actual_arrival_time = fields.Datetime.now()
            if record.is_late:
                raise ValidationError("❌ Customer terlambat, booking hangus")

            record.table_id.status = 'occupied'
            record.state = 'in_progress'

    def action_done(self):
        for record in self:
            if record.table_id:
                record.table_id.status = 'available'
            record.state = 'done'

    def action_cancel(self):
        for record in self:
            if record.table_id:
                record.table_id.status = 'available'
            record.state = 'cancelled'

    def action_mark_no_show(self):
        for record in self:
            if record.table_id:
                record.table_id.status = 'available'
            record.state = 'no_show'

    # ================= CRON =================

    def _cron_check_timeout_bookings(self):
        limit = datetime.now() - timedelta(minutes=15)
        bookings = self.search([
            ('state', '=', 'confirmed'),
            ('booking_date', '<', limit),
        ])
        for b in bookings:
            b.action_mark_no_show()