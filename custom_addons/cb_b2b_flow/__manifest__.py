# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — B2B internal flow',
    'version': '17.0.1.0.0',
    'summary': 'سحب نشاط B2B من مخزن المحل بسعر التكلفة، والحساب الجاري بين النشاطين، والتسوية من بنك لبنك',
    'description': """
CareerBook — B2B internal flow
==============================

The workshop is **one legal entity**: one tax number, one warehouse, one POS.
Inside it there are two activities — the shop (B2C) and the supply line that
sells to factories (B2B). The B2B side does not buy from the shop: it *pulls
goods off the shop shelf*, delivers them, and pays the shop **after** the
factory pays it. Nothing in standard Odoo models that without inventing an
invoice between a company and itself.

This module adds the three objects that do:

``cb.internal.advance``
    A pull of goods from the shop shelf (``WH/Stock``) to the B2B sub-location
    (``WH/Stock/التوريدات``), valued **at cost** (``product.standard_price``,
    plus an optional markup that defaults to 0). It creates and validates a
    normal internal transfer, so the stock on hand stays exact and no
    accounting entry — and no VAT — is generated inside the same company.

``cb.b2b.settlement``
    The money leg: an **internal transfer payment** from the B2B bank journal to
    the B2C bank journal. It settles advances (fully or partially) and the open
    balance of each activity is always visible.

``res.config.settings``
    Where the two analytic accounts, the two bank journals, the sub-location and
    the transfer price rule live. ``cb.b2b.mode`` documents the alternative
    (two real companies) that the module deliberately does **not** implement.

Read together, the two legs answer the workshop's question: *how much of the
shop's stock is sitting with B2B today, and how much does B2B still owe it?*
""",
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Inventory/Inventory',
    'license': 'LGPL-3',
    'depends': ['stock_account', 'account', 'mail'],
    'data': [
        'security/cb_b2b_security.xml',
        'security/ir.model.access.csv',
        'data/cb_b2b_sequence.xml',
        'views/cb_internal_advance_views.xml',
        'views/cb_b2b_settlement_views.xml',
        'views/stock_picking_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
