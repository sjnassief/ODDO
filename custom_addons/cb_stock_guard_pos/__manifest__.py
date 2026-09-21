# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Stock Guard for Point of Sale',
    'version': '17.0.1.0.0',
    'summary': 'Applies the CareerBook no-overselling rule inside the POS keypad.',
    'description': """
Bridge module: installs itself automatically whenever both
**CareerBook Stock Guard** and **Point of Sale** are present.

It patches the POS order line so a quantity above available stock is
refused at the keypad — offline-safe, using the stock snapshot loaded with
the session.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Sales/Point of Sale',
    'license': 'LGPL-3',
    'depends': ['cb_stock_guard', 'point_of_sale'],
    'assets': {
        'point_of_sale._assets_pos': [
            'cb_stock_guard_pos/static/src/js/pos_stock_guard.js',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': True,
}
