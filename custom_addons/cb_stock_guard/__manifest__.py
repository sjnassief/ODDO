# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Stock Guard (No Overselling)',
    'version': '17.0.1.1.0',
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

17.0.1.1.0 — يعمل بدون ``sale_stock``
------------------------------------
الموديول بيعتمد على ``stock`` + ``sale_management``، و``sale_stock`` **مش** في
``deploy/lean-addons.txt``، يعني مفيش ``sale.order.warehouse_id`` على السيرفر.
حارس سطر أمر البيع كان بيقرا الحقل ده مباشرة — من الـonchange (وقت الكتابة)
ومن الـconstraint (وقت الحفظ) — فكان كل سطر بيع بيرمي:

    AttributeError: 'sale.order' object has no attribute 'warehouse_id'

وشاشة المبيعات كلها كانت بترد «Odoo Server Error». دلوقتي الموقع بيتحدد من
مخزن الأمر لو ``sale_stock`` مركّب، ومن أول مخزن للشركة لو مش مركّب
(``models/sale_order_line.py``)، والاختبارات في
``tests/test_sale_order_line.py`` بتغطي الحالتين وبتتأكد إن منع البيع الزيادة
لسه شغال.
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
