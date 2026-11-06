# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — POS guard',
    'version': '17.0.1.0.0',
    'summary': 'ممنوع تقفيل الدرج بفرق كاش، وممنوع بيع صنف أقل من تكلفته من الكاشير',
    'description': """
CareerBook — POS guard
======================

Two silent leaks in a workshop's till, closed:

* **The drawer must balance.** Closing a session whose counted cash differs from
  the expected amount is refused, with the difference named in the message and
  the tolerance (default 0) available in Settings. A manager can widen the
  tolerance; nobody can widen it by accident, because it is a setting, not a
  click.
* **No selling below cost.** A POS line priced under the product's cost (after
  the line discount) is refused for a cashier; a manager account can still do it,
  deliberately. Products with no cost set are left alone, and returns are not
  affected.

Both guards are switched in *Point of Sale → Configuration → Settings*.
""",
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Sales/Point of Sale',
    'license': 'LGPL-3',
    'depends': ['point_of_sale'],
    'data': [
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
