# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Cheques',
    'version': '17.0.1.0.0',
    'summary': 'سجل الشيكات: وارد وصادر، تواريخ الاستحقاق، التحصيل والارتداد، وملف لكل مورد',
    'description': """
CareerBook — Cheques
====================

Odoo Community has no cheque register: an outgoing post-dated cheque to a
supplier is invisible until somebody remembers to pay it, and the amount a
customer still owes on cheques sits outside the books. This module is the
register.

* **Both directions** — incoming cheques from customers, outgoing cheques to
  suppliers, on one list with the same states.
* **Due dates** — every cheque carries its issue date and its due date, so the
  portfolio can be read by *when it has to be honoured*, not by when it was
  written. Filters for *due in 7 days*, *due in 30 days* and *overdue*.
* **Life cycle** — ``draft → registered → deposited → collected``, with
  ``returned`` (the bank bounced it) and ``cancelled``; every step is logged in
  the chatter.
* **The books** — ``Collected`` creates and posts the ``account.payment`` in the
  bank/cash journal, and reconciles it with the invoices selected on the cheque
  when it can. A returned cheque reverses nothing silently: it goes back to
  ``registered`` with a reason and the payment is cancelled.
* **Per partner** — the pivot view answers the question the workshop asked:
  *how much of everything we sent this supplier went out as cheques, and when*.
* **Per company** — a multi-company record rule, ``check_company`` on the
  journal, and the company's currency on the amount.

Cheque numbering is free text (the number printed on the leaf) but the module
also provides ``ir.sequence`` shortcuts for a shop that writes its own series.
""",
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Accounting/Accounting',
    'license': 'LGPL-3',
    'depends': ['account', 'mail'],
    'data': [
        'security/cb_cheques_security.xml',
        'security/ir.model.access.csv',
        'data/cb_cheque_sequence.xml',
        'views/cb_cheque_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
