{
    'name': 'Reservation System',
    'version': '1.0',
    'category': 'Services',
    'summary': 'Restaurant Table Reservation System',
    'author': 'Your Name',
    'depends': ['base', 'mail', 'web'],
    'data': [
        'security/ir.model.access.csv',
        'data/cron_jobs.xml',
        'views/reservation_views.xml',
        'views/reservation_menu.xml',      # ← PINDAH KE SINI (SEBELUM table views)
        'views/restaurant_table_views.xml', # ← INI JADI TERAKHIR
    ],
    'installable': True,
    'application': True,
}