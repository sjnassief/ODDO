# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Stock Guard (No Overselling)',
    'version': '17.0.1.0.0',
    'summary': 'Blocks selling more than the quantity actually on hand — '
               'while the line is being typed, not after it is saved.',
    'description': """
CareerBook Stock Guard
======================

Prevents overselling across **Sales Orders**, **Invoices**, **Delivery
orders** and the **Point of Sale**.

Design goal
-----------
The block happens **as the quantity is entered** (onchange / keystroke),
not at confirmation time. The user is stopped before committing a wrong
number, which is the whole point of the request.

Layers
------
1. ``@api.onchange`` on sale.order.line / account.move.line / stock.move —
   fires the moment the qty field loses focus, resets it to the maximum
   available and shows a warning.
2. ``@api.constrains`` — the hard backstop for RPC / import / API writes
   that never trigger an onchange.
3. A POS patch that refuses the keypad input itself, so the cashier can
   never push the line past stock.

Configuration (Settings > Inventory > CareerBook Stock Guard)
-------------------------------------------------------------
* **Enforcement level** — Block (hard error) or Warn (message only).
* **Quantity basis** — Free To Use (on hand minus reserved, default) or
  On Hand.
* **Scope toggles** — enable/disable per app (Sales, Invoicing, Stock, POS).
* **Allow negative stock for** — a product/category allowlist for
  drop-shipped or made-to-order goods.

Only **storable** products (``type == 'product'``) are ever checked;
services and consumables are untouched.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Inventory/Inventory',
    'license': 'LGPL-3',
    # NB: point_of_sale is deliberately NOT a dependency. The POS layer lives
    # in the auto-installing bridge module `cb_stock_guard_pos`, so a
    # deployment without the POS app does not have to carry it.
    'depends': ['stock', 'sale_management', 'account'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/product_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
