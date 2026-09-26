# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Accounting',
    'version': '17.0.1.0.0',
    'summary': 'Complete financial reporting: Balance Sheet, P&L, Trial '
               'Balance, Ledgers, Ageing, Tax and Journal Audit — with '
               'Excel/PDF export and drill-through to the real entries.',
    'description': """
CareerBook Accounting
=====================

Odoo Community ships the *bookkeeping* (invoices, entries, taxes) but none of
the **financial statements** — Balance Sheet, Profit & Loss, Trial Balance,
ledgers and ageing are Enterprise-only. This app supplies them, computed
directly from ``account.move.line``.

Reports
-------
============================  =========================================
Balance Sheet                 Cumulative, with current-year earnings
                              split from retained earnings
Profit and Loss               Period movements, with margin percentages
Trial Balance                 Opening + Debit − Credit = Closing
General Ledger                Per account, foldable to journal items
                              with a running balance
Partner Ledger                Per partner, foldable to open items
Aged Receivable / Payable     Six ageing buckets from the due date
Tax Report                    Net base and tax per tax, sales vs
                              purchases, and the resulting tax payable
Journal Audit                 Every entry per journal for the period
============================  =========================================

What makes it usable
--------------------
* **Drill-through everywhere.** Any figure opens the journal items behind it
  — through the ORM, so record rules apply.
* **Quick actions in the report.** Create an entry, invoice or bill, jump to
  payments, open the unreconciled items, or lock the period without leaving
  the screen.
* **Excel and PDF export** of exactly what is on screen, filters included.
  The XLSX writes real numbers, not text, so columns can be totalled.
* **Comparison columns** on the Balance Sheet and P&L: previous period or
  same period last year, up to four columns.
* **Fiscal-year aware.** Period presets and the earnings split follow the
  company's fiscal year, not the calendar.

Design notes
------------
* Reporting date is ``account.move.line.date``; ``parent_state`` is stored,
  so filtering never needs a join to ``account_move``.
* All amounts are company currency (the stored ``debit``/``credit``/
  ``balance`` columns), so multi-company consolidation aggregates correctly.
* Account, journal and tax names are **always** resolved through the ORM:
  they are translated JSONB columns and a raw ``SELECT`` would return a JSON
  blob in the wrong language.
* ``off_balance`` accounts are excluded from every statement total.
* One generic line shape serves the screen, the spreadsheet and the PDF, so
  the three can never disagree.

Security
--------
Reading requires one of Odoo's own accounting groups (*Read-only*,
*Invoicing*, *Accountant* or *Manager*); the RPC endpoint enforces this
itself, not just the menu. Aggregates are computed in SQL and therefore
bypass record rules — grant these groups only to people allowed to see the
company-wide ledger. Locking a period requires *Accounting Manager*.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Accounting/Accounting',
    'license': 'LGPL-3',
    'depends': ['web', 'account'],
    'data': [
        'security/ir.model.access.csv',
        'report/report_financial.xml',
        'views/cb_accounting_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'cb_accounting/static/src/scss/accounting.scss',
            'cb_accounting/static/src/js/**/*.js',
            'cb_accounting/static/src/xml/**/*.xml',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
