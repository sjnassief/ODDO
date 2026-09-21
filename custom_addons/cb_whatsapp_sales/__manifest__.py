# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — WhatsApp for CRM, Sales & Invoicing',
    'version': '17.0.1.0.0',
    'summary': 'Adds the WhatsApp and Call buttons to leads, sales orders '
               'and invoices.',
    'description': """
Bridge module. Installs itself automatically when **CareerBook WhatsApp**
is present together with CRM, Sales or Invoicing.

It attaches the WhatsApp / Call actions to:

* **CRM leads and opportunities** — with templates that know the
  opportunity name and expected revenue.
* **Sales orders** — templates referencing the order number and total.
* **Customer invoices** — templates referencing the amount still due and
  the due date, for payment chasing.

Kept separate from ``cb_whatsapp`` so a deployment without CRM or
Accounting is not forced to install them.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Sales/CRM',
    'license': 'LGPL-3',
    'depends': ['cb_whatsapp', 'crm', 'sale_management', 'account'],
    'data': [
        'data/cb_whatsapp_template_data.xml',
        'views/crm_lead_views.xml',
        'views/sale_order_views.xml',
        'views/account_move_views.xml',
        'views/res_partner_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
}
