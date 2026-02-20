from odoo import models, fields, api

class RestaurantTable(models.Model):
    _name = 'restaurant.table'
    _description = 'Restaurant Table Management'
    _rec_name = 'name'
    _order = 'floor, table_type, capacity'

    name = fields.Char(
        string='Table Name',
        required=True,
        help='Nama meja (Meja 1, Meja 2, dll)'
    )
    
    floor = fields.Selection([
        ('1', 'Lantai 1'),
        ('2', 'Lantai 2'),
        ('3', 'Lantai 3'),
    ], string='Floor', required=True, default='1')
    
    table_type = fields.Selection([
        ('regular', 'Regular'),
        ('vip', 'VIP'),
    ], string='Table Type', required=True, default='regular')
    
    capacity = fields.Selection([
        ('2', '2 Orang'),
        ('4', '4 Orang'),
        ('8', '8 Orang'),
    ], string='Capacity', required=True, default='2')
    
    status = fields.Selection([
        ('available', 'Available'),
        ('occupied', 'Occupied'),
        ('reserved', 'Reserved'),
        ('maintenance', 'Maintenance'),
    ], string='Status', default='available', tracking=True)
    
    deposit_amount = fields.Float(
        string='Deposit Amount',
        required=True,
        help='Uang muka untuk booking (Rupiah)'
    )
    
    minimum_charge = fields.Float(
        string='Minimum Charge',
        required=True,
        help='Minimum belanja wajib (Rupiah)'
    )
    
    active = fields.Boolean(
        default=True
    )
    
    notes = fields.Text(
        string='Notes',
        help='Catatan khusus (misal: dekat jendela, smoking area, dll)'
    )
    
    # Statistics
    reservation_count = fields.Integer(
        string='Total Reservations',
        compute='_compute_reservation_count'
    )       
    
    queue_count = fields.Integer(
        string='Total Queues',
        compute='_compute_queue_count'
    )
    
    def _compute_reservation_count(self):
        for table in self:
            table.reservation_count = self.env['reservation.booking'].search_count([
                ('table_id', '=', table.id)
            ])
    
    def _compute_queue_count(self):
        for table in self:
            table.queue_count = self.env['queue.ticket'].search_count([
                ('table_id', '=', table.id)
            ])
    
    @api.model
    def get_available_tables(self, table_type, capacity, booking_date=None):
        """Get available tables for booking or queue"""
        domain = [
            ('table_type', '=', table_type),
            ('capacity', '=', capacity),
            ('status', '=', 'available'),
            ('active', '=', True),
        ]
        
        tables = self.search(domain)
        
        # If booking date provided, check for conflicts
        if booking_date:
            # Check reservations on that date
            conflicting_reservations = self.env['reservation.booking'].search([
                ('booking_date', '=', booking_date),
                ('state', 'in', ['confirmed', 'in_progress']),
            ])
            
            occupied_table_ids = conflicting_reservations.mapped('table_id').ids
            tables = tables.filtered(lambda t: t.id not in occupied_table_ids)
        
        return tables
    
    def action_set_available(self):
        self.status = 'available'
    
    def action_set_occupied(self):
        self.status = 'occupied'
    
    def action_set_reserved(self):
        self.status = 'reserved'
    
    def action_set_maintenance(self):
        self.status = 'maintenance'