{
    'name': 'Queue Management System',
    'version': '1.0',
    'category': 'Services',
    'summary': 'Queue Management for Kitchen/Restaurant',
    'author': 'Your Name',
    'depends': ['base', 'mail', 'reservation_system'],  # ← TAMBAH reservation_system
    'data': [
        'security/ir.model.access.csv',
        'report/queue_ticket_report.xml',
        'views/queue_ticket_views.xml',      # ← HARUS SEBELUM queue_menu.xml!
        'views/queue_kitchen_display.xml',
        'views/queue_menu.xml',              # ← TERAKHIR!
        'data/cron_jobs.xml',
    ],
    'installable': True,
    'application': True,
}