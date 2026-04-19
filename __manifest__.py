{
    'name': 'My First Module',
    'version': '17.0.1.0.0',
    'summary': 'My first Odoo module',
    'description': 'This is my first custom Odoo module',
    'author': 'Shady',
    'category': 'Tools',
    'depends': ['base'],
    'data': [
        'security/ir.model.access.csv',
        'views/product_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}