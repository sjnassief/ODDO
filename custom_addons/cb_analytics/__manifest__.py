# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Business Analytics',
    'version': '17.0.1.0.0',
    'summary': 'One decision-grade dashboard over sales, customers, products, '
               'purchasing, suppliers, inventory, finance and POS.',
    'description': """
CareerBook Business Analytics
=============================

A single analytical dashboard that answers the questions a manager actually
asks — *what sells, who buys, who owes me, what is dead stock, which
supplier is a risk* — without building a report per question.

Tabs
----
* **Overview** — headline KPIs with period-over-period deltas, revenue vs
  spend trend, and an automatic *Insights* feed (concentration risk, margin
  erosion, overdue exposure, dormant customers, dead stock...).
* **Sales** — revenue trend, largest invoices, revenue by salesperson, by
  sales team, by product category, and by weekday.
* **Products** — best sellers by revenue *and* by quantity (they are rarely
  the same list), margin per product, and the worst performers.
* **Customers** — top customers, new vs returning revenue, customer
  concentration (top-10 share / HHI), average days-to-pay per customer,
  dormant customers, and receivable ageing.
* **Purchasing** — spend trend, top suppliers, most purchased products,
  supplier concentration and payable ageing.
* **Inventory** — on-hand valuation, dead / slow-moving stock, negative
  stock, and products below reorder point.
* **Finance** — revenue vs cost of sales vs gross margin, collection
  efficiency, and overdue exposure.
* **POS** — takings by day and by hour, top cashiers and top POS products.

Design notes
------------
* **Invoice-based.** Revenue is measured from *posted* customer invoices
  and credit notes (``account.move``), not from quotations, so the numbers
  reconcile with the general ledger. Credit notes are subtracted.
* **Company-currency.** Every amount is read from the stored
  company-currency columns (``balance`` / ``amount_residual``), so a
  multi-currency database aggregates correctly.
* **Degrades gracefully.** Purchasing, Inventory and POS tabs appear only
  when the matching app is installed. The module itself depends only on
  ``account``.
* **One query per tab, computed in PostgreSQL.** Aggregation never pulls
  record sets into Python, so it stays fast on large databases.

Security
--------
Access is gated by the *Business Analytics / Viewer* and *Manager* groups.
Aggregates are computed in SQL and therefore **bypass record rules** — only
grant these groups to people allowed to see company-wide figures. Viewers
are still limited to the companies currently enabled in their company
switcher.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Productivity/Reporting',
    'license': 'LGPL-3',
    'depends': ['web', 'account'],
    'data': [
        'security/cb_analytics_security.xml',
        'security/ir.model.access.csv',
        'views/cb_analytics_actions.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'cb_analytics/static/src/scss/analytics.scss',
            'cb_analytics/static/src/js/**/*.js',
            'cb_analytics/static/src/xml/**/*.xml',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
