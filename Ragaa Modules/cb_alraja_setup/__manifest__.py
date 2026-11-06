# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Alraja for equipment: setup',
    'version': '17.0.1.0.0',
    'summary': 'فحص وتطبيق تهيئة «الرجاء للمعدات»: اليوميات، النشاطين، الكاشير، موقع B2B، والتوزيع التحليلي',
    'description': """
CareerBook — Alraja setup
=========================

The specification of «الرجاء للمعدات» is a document; this module is the button
that turns it into a configuration, and the audit that proves the database
matches it afterwards.

* **Audit** — reads the database and reports, requirement by requirement, what
  exists and what is missing. It writes nothing.
* **Apply** — creates only what is missing, so it is idempotent: the second run
  creates nothing. Then it stores the ids in ``ir.config_parameter``, which is
  how ``cb_b2b_flow`` finds the two activities, the two banks and the B2B shelf.
* **Journal-based analytic distribution** — Odoo 17 can distribute an analytic
  account by partner, product, category, account prefix and company, but not by
  journal. Two extra lines of code in ``account.analytic.distribution.model``
  and ``account.move.line`` add the criterion that matters here: a line booked
  in ``SALB2B`` is B2B, a line booked in ``POS`` is B2C — including the product
  lines of invoices, without which the per-activity P&L would show revenue but
  no cost.
* **What it refuses to touch** — company currency, chart of accounts, costing
  method and module uninstalls. On a database with movements those four are how
  an accountant loses a week; they are reported as *to do by hand*, with the
  reason, instead of being applied silently.
""",
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Accounting/Configuration',
    'license': 'LGPL-3',
    'depends': ['account', 'stock_account', 'point_of_sale',
                'cb_cheques', 'cb_b2b_flow', 'cb_pos_guard'],
    'data': [
        'security/ir.model.access.csv',
        'views/cb_alraja_setup_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
