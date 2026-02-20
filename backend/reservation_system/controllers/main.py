from odoo import http
from odoo.http import request
import json
from datetime import datetime, timedelta


class ReservationAPI(http.Controller):
    
    def _cors_response(self, data=None):
        """Helper untuk return response dengan CORS headers"""
        if data is None:
            data = ''
        
        response = request.make_json_response(data)
        response.headers['Access-Control-Allow-Origin'] = '*'
        response.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
        response.headers['Access-Control-Max-Age'] = '86400'
        return response
    
    # ========== RESERVATION ENDPOINTS ==========
    
    @http.route('/api/tables/available', type='http', auth='public', methods=['POST', 'OPTIONS'], csrf=False, cors='*')
    def get_available_tables(self, **kwargs):
        """Get available tables for booking"""
        # Handle OPTIONS preflight
        if request.httprequest.method == 'OPTIONS':
            return self._cors_response()
        
        try:
            # Parse JSON body
            data = json.loads(request.httprequest.data.decode('utf-8'))
            params = data.get('params', {})
            
            floor = params.get('floor', '1')
            party_size = params.get('party_size', '2')
            booking_date_str = params.get('booking_date')
            
            booking_date = None
            if booking_date_str:
                booking_date = datetime.strptime(booking_date_str, '%Y-%m-%d %H:%M:%S')
            
            Table = request.env['restaurant.table'].sudo()
            tables = Table.search([
                ('floor', '=', floor),
                ('capacity', '=', party_size),
                ('status', '=', 'available'),
                ('active', '=', True),
            ])
            
            if booking_date:
                Reservation = request.env['reservation.booking'].sudo()
                duration_hours = 2
                end_time = booking_date + timedelta(hours=duration_hours)
                
                conflicts = Reservation.search([
                    ('state', 'in', ['confirmed', 'in_progress']),
                    ('booking_date', '<', end_time),
                ])
                
                occupied_table_ids = []
                for res in conflicts:
                    res_end = res.booking_date + timedelta(hours=res.duration_hours)
                    if res_end > booking_date:
                        occupied_table_ids.append(res.table_id.id)
                
                tables = tables.filtered(lambda t: t.id not in occupied_table_ids)
            
            result = []
            for table in tables:
                result.append({
                    'id': table.id,
                    'name': table.name,
                    'floor': table.floor,
                    'table_type': table.table_type,
                    'capacity': table.capacity,
                    'deposit_amount': table.deposit_amount,
                    'minimum_charge': table.minimum_charge,
                })
            
            return self._cors_response({
                'jsonrpc': '2.0',
                'id': None,
                'result': {
                    'success': True,
                    'tables': result,
                    'count': len(result),
                    'floor_info': {
                        '1': 'Regular',
                        '2': 'VIP',
                        '3': 'VIP'
                    }.get(floor, 'Unknown')
                }
            })
            
        except Exception as e:
            return self._cors_response({
                'jsonrpc': '2.0',
                'id': None,
                'result': {
                    'success': False,
                    'error': str(e)
                }
            })
    
    @http.route('/api/reservation/create', type='http', auth='public', methods=['POST', 'OPTIONS'], csrf=False, cors='*')
    def create_reservation(self, **kwargs):
        if request.httprequest.method == 'OPTIONS':
            return self._cors_response()
        
        try:
            data = json.loads(request.httprequest.data.decode('utf-8'))
            params = data.get('params', {})
            
            customer_name = params.get('customer_name')
            customer_phone = params.get('customer_phone')
            customer_email = params.get('customer_email')
            booking_date_str = params.get('booking_date')
            floor = params.get('floor', '1')
            party_size = params.get('party_size', '2')
            duration_hours = float(params.get('duration_hours', 2))
            notes = params.get('notes', '')
            branch_id = params.get('branch_id') 
            
            # Validation
            if not all([customer_name, customer_phone, booking_date_str, branch_id]):  
                return self._cors_response({
                    'jsonrpc': '2.0',
                    'id': None,
                    'result': {'success': False, 'error': 'Missing required fields'}
                })
            
            # Parse date
            booking_date = datetime.strptime(booking_date_str, '%Y-%m-%d %H:%M:%S')
            
            
            # Validate H-1
            today_end = datetime.now().replace(hour=23, minute=59, second=59)
            if booking_date <= today_end:
                return self._cors_response({
                    'jsonrpc': '2.0',
                    'id': None,
                    'result': {'success': False, 'error': 'Booking harus minimal H-1!'}
                })
            
            # Validate operating hours (08:00 - 22:00)
            booking_hour = booking_date.hour
            end_time = booking_date + timedelta(hours=duration_hours)
            end_hour = end_time.hour
            
            if booking_hour < 8:
                return self._cors_response({
                    'jsonrpc': '2.0',
                    'id': None,
                    'result': {'success': False, 'error': 'Restoran buka jam 08:00. Silakan pilih waktu setelahnya.'}
                })
            
            if booking_hour >= 22:
                return self._cors_response({
                    'jsonrpc': '2.0',
                    'id': None,
                    'result': {'success': False, 'error': 'Restoran tutup jam 22:00. Booking terakhir jam 20:00.'}
                })
            
            if end_hour > 22:
                return self._cors_response({
                    'jsonrpc': '2.0',
                    'id': None,
                    'result': {
                        'success': False, 
                        'error': f'Waktu makan akan selesai jam {end_hour}:00, melebihi jam tutup (22:00). Pilih waktu lebih awal.'
                    }
                })
            # ========== END VALIDASI ==========
            
            Partner = request.env['res.partner'].sudo()
            customer = Partner.search([('phone', '=', customer_phone)], limit=1)
            
            if not customer:
                customer = Partner.create({
                    'name': customer_name,
                    'phone': customer_phone,
                    'email': customer_email or False,
                })
            
            Table = request.env['restaurant.table'].sudo()
            Reservation = request.env['reservation.booking'].sudo()
            
            # Recalculate end_time for conflict check
            end_time = booking_date + timedelta(hours=duration_hours)
            conflicts = Reservation.search([
                ('state', 'in', ['confirmed', 'in_progress']),
                ('booking_date', '<', end_time),
            ])
            
            occupied_table_ids = []
            for res in conflicts:
                res_end = res.booking_date + timedelta(hours=res.duration_hours)
                if res_end > booking_date:
                    occupied_table_ids.append(res.table_id.id)
            
            available_tables = Table.search([
                ('floor', '=', floor),
                ('capacity', '=', party_size),
                ('active', '=', True),
                ('id', 'not in', occupied_table_ids),
            ], limit=1)
            
            if not available_tables:
                floor_type = {'1': 'Regular', '2': 'VIP', '3': 'VIP'}.get(floor, 'Unknown')
                return self._cors_response({
                    'jsonrpc': '2.0',
                    'id': None,
                    'result': {
                        'success': False,
                        'error': f'Tidak ada meja {floor_type} (Lantai {floor}) tersedia'
                    }
                })
            
            reservation = Reservation.create({
                'customer_id': customer.id,
                'branch_id': int(branch_id),  
                'booking_date': booking_date,
                'table_type': available_tables[0].table_type,
                'party_size': party_size,
                'duration_hours': duration_hours,
                'table_id': available_tables[0].id,
                'notes': notes,
            })
            
            return self._cors_response({
                'jsonrpc': '2.0',
                'id': None,
                'result': {
                    'success': True,
                    'reservation': {
                        'reference': reservation.reference,
                        'booking_date': reservation.booking_date.strftime('%Y-%m-%d %H:%M:%S'),
                        'end_time': reservation.end_time.strftime('%Y-%m-%d %H:%M:%S') if reservation.end_time else None,
                        'table_type': reservation.table_type,
                        'party_size': reservation.party_size,
                        'deposit_amount': reservation.deposit_amount,
                        'minimum_charge': reservation.minimum_charge,
                        'payment_status': reservation.payment_status,
                        'state': reservation.state,
                        'table': {
                            'name': reservation.table_id.name,
                            'floor': reservation.table_id.floor,
                        }
                    }
                }
            })
            
        except Exception as e:
            return self._cors_response({
                'jsonrpc': '2.0',
                'id': None,
                'result': {'success': False, 'error': str(e)}
            })
    
    @http.route('/api/reservation/check', type='http', auth='public', methods=['POST', 'OPTIONS'], csrf=False, cors='*')
    def check_reservation(self, **kwargs):
        """Check reservation status"""
        if request.httprequest.method == 'OPTIONS':
            return self._cors_response()
        
        try:
            data = json.loads(request.httprequest.data.decode('utf-8'))
            params = data.get('params', {})
            
            reference = params.get('reference')
            phone = params.get('phone')
            
            if not reference:
                return self._cors_response({
                    'jsonrpc': '2.0',
                    'id': None,
                    'result': {'success': False, 'error': 'Missing reference'}
                })
            
            Reservation = request.env['reservation.booking'].sudo()
            domain = [('reference', '=', reference)]
            if phone:
                domain.append(('customer_id.phone', '=', phone))
            
            reservation = Reservation.search(domain, limit=1)
            
            if not reservation:
                return self._cors_response({
                    'jsonrpc': '2.0',
                    'id': None,
                    'result': {'success': False, 'error': 'Reservation not found'}
                })
            
            return self._cors_response({
                'jsonrpc': '2.0',
                'id': None,
                'result': {
                    'success': True,
                    'reservation': {
                        'reference': reservation.reference,
                        'customer_name': reservation.customer_id.name,
                        'booking_date': reservation.booking_date.strftime('%Y-%m-%d %H:%M:%S'),
                        'end_time': reservation.end_time.strftime('%Y-%m-%d %H:%M:%S') if reservation.end_time else None,
                        'table_type': reservation.table_type,
                        'party_size': reservation.party_size,
                        'deposit_amount': reservation.deposit_amount,
                        'minimum_charge': reservation.minimum_charge,
                        'payment_status': reservation.payment_status,
                        'state': reservation.state,
                        'table': {
                            'name': reservation.table_id.name,
                            'floor': reservation.table_id.floor,
                        } if reservation.table_id else None,
                        'notes': reservation.notes or '',
                    }
                }
            })
            
        except Exception as e:
            return self._cors_response({
                'jsonrpc': '2.0',
                'id': None,
                'result': {'success': False, 'error': str(e)}
            })
    
    @http.route('/api/queue/create', type='http', auth='public', methods=['POST', 'OPTIONS'], csrf=False, cors='*')
    def create_queue(self, **kwargs):
        if request.httprequest.method == 'OPTIONS':
            return self._cors_response()
        
        try:
            data = json.loads(request.httprequest.data.decode('utf-8'))
            params = data.get('params', {})
            
            Queue = request.env['queue.ticket'].sudo()
            ticket = Queue.create({
                'customer_name': params.get('customer_name'),
                'customer_phone': params.get('customer_phone'),
                'party_size': params.get('party_size', '2'),
                'duration_hours': params.get('duration_hours', '2'),  # ← TAMBAH INI
                'table_preference': params.get('table_preference', 'regular'),
                'special_request': params.get('special_request', ''),
                'branch_id': int(params.get('branch_id')),
            })
            
            return self._cors_response({
                'jsonrpc': '2.0',
                'id': None,
                'result': {
                    'success': True,
                    'queue': {
                        'queue_number': ticket.queue_number,
                        'customer_name': ticket.customer_name,
                        'party_size': ticket.party_size,
                        'duration_hours': ticket.duration_hours,  # ← TAMBAH INI
                        'table_preference': ticket.table_preference,
                        'queue_position': ticket.queue_position,
                        'estimated_wait_time': ticket.estimated_wait_time,
                        'state': ticket.state,
                    }
                }
            })
        except Exception as e:
            return self._cors_response({
                'jsonrpc': '2.0',
                'id': None,
                'result': {'success': False, 'error': str(e)}
            })
    
    @http.route('/api/queue/check', type='http', auth='public', methods=['POST', 'OPTIONS'], csrf=False, cors='*')
    def check_queue(self, **kwargs):
        if request.httprequest.method == 'OPTIONS':
            return self._cors_response()
        
        try:
            data = json.loads(request.httprequest.data.decode('utf-8'))
            params = data.get('params', {})
            
            Queue = request.env['queue.ticket'].sudo()
            domain = [('queue_number', '=', params.get('queue_number'))]
            if params.get('phone'):
                domain.append(('customer_phone', '=', params.get('phone')))
            
            ticket = Queue.search(domain, limit=1)
            
            if not ticket:
                return self._cors_response({
                    'jsonrpc': '2.0',
                    'id': None,
                    'result': {'success': False, 'error': 'Queue not found'}
                })
            
            return self._cors_response({
                'jsonrpc': '2.0',
                'id': None,
                'result': {
                    'success': True,
                    'queue': {
                        'queue_number': ticket.queue_number,
                        'customer_name': ticket.customer_name,
                        'party_size': ticket.party_size,
                        'table_preference': ticket.table_preference,
                        'queue_position': ticket.queue_position,
                        'estimated_wait_time': ticket.estimated_wait_time,
                        'state': ticket.state,
                        'table': {
                            'name': ticket.table_id.name,
                            'floor': ticket.table_id.floor,
                        } if ticket.table_id else None,
                        'called_time': ticket.called_time.strftime('%Y-%m-%d %H:%M:%S') if ticket.called_time else None,
                    }
                }
            })
        except Exception as e:
            return self._cors_response({
                'jsonrpc': '2.0',
                'id': None,
                'result': {'success': False, 'error': str(e)}
            })
    
    @http.route('/api/branches/list', type='http', auth='public', methods=['POST', 'OPTIONS'], csrf=False, cors='*')
    def list_branches(self, **kwargs):
        if request.httprequest.method == 'OPTIONS':
            return self._cors_response()
        
        try:
            Branch = request.env['queue.branch'].sudo()
            branches = Branch.search([('active', '=', True)])
            
            result = []
            for branch in branches:
                result.append({
                    'id': branch.id,
                    'name': branch.name,
                    'code': branch.code,
                    'address': branch.address or '',
                })
            
            return self._cors_response({
                'jsonrpc': '2.0',
                'id': None,
                'result': {
                    'success': True,
                    'branches': result
                }
            })
        except Exception as e:
            return self._cors_response({
                'jsonrpc': '2.0',
                'id': None,
                'result': {'success': False, 'error': str(e)}
            })
        



        