# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — WhatsApp & Click-to-Call',
    'version': '17.0.1.0.0',
    'summary': 'WhatsApp and one-click phone dialling from leads, contacts, '
               'sales orders, invoices and tickets.',
    'description': """
CareerBook WhatsApp & Click-to-Call
===================================

Adds two actions wherever a customer phone number lives:

* **WhatsApp** — opens the conversation with that customer, pre-filled with
  a message template that already knows the record (customer name,
  opportunity, order number, amount due…).
* **Call** — a ``tel:`` link, so clicking it dials from the phone or softphone
  paired with the computer.

Both log an entry in the record's chatter, so the follow-up history stays
complete even though the conversation itself happens outside Odoo.

Where the buttons appear
------------------------
CRM leads/opportunities, Contacts, Sales Orders, Invoices and Helpdesk
tickets — in the form header, the list view and the kanban card.

Message templates
-----------------
Per-model, editable templates with placeholders (``{{ customer_name }}``,
``{{ record_name }}``, ``{{ amount }}``, ``{{ user_name }}``, …). Arabic and
English versions ship out of the box, and the template follows the
customer's language automatically.

About "inside the program"
--------------------------
WhatsApp Web sends ``X-Frame-Options: DENY``, so Meta does not permit it to
be embedded in an iframe — no module can change that. This module therefore
ships the two supported routes:

1. **Deep link (active now)** — ``wa.me`` opens the chat in a side panel tab
   or the desktop app, pre-filled and logged. No account, no cost.
2. **Cloud API (prepared, not enabled)** — the model layer, message log and
   settings are already in place to send and receive messages *inside* the
   Odoo chatter. Enabling it needs a Meta Business account, a registered
   number and approved templates. See ``models/cb_whatsapp_account.py``.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Sales/CRM',
    'license': 'LGPL-3',
    'depends': ['base', 'mail', 'phone_validation'],
    'data': [
        'security/cb_whatsapp_security.xml',
        'security/ir.model.access.csv',
        'data/cb_whatsapp_template_data.xml',
        'views/cb_whatsapp_template_views.xml',
        'views/cb_whatsapp_message_views.xml',
        'views/res_config_settings_views.xml',
        'wizard/cb_whatsapp_compose_views.xml',
        'views/cb_whatsapp_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'cb_whatsapp/static/src/scss/whatsapp.scss',
            'cb_whatsapp/static/src/js/whatsapp_widget.js',
            'cb_whatsapp/static/src/xml/whatsapp_widget.xml',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
