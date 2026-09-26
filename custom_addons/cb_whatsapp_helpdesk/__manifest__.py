# -*- coding: utf-8 -*-
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
{

    'name': 'CareerBook — WhatsApp for Helpdesk',
    'version': '17.0.1.0.1',
    'summary': 'Adds the WhatsApp and Call buttons to helpdesk tickets.',
    'description': """
Bridge module. Installs itself automatically when **CareerBook WhatsApp**
and **Helpdesk Management** are both present.

Support agents can message or call the requester straight from the ticket,
with the ticket number pre-filled in the message. Every touchpoint is logged
in the ticket chatter, so the conversation history stays with the ticket
even though the chat itself happens in WhatsApp.

Tickets have no phone field of their own, so the number is taken from the
linked contact.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Services/Helpdesk',
    # This module extends OCA's AGPL-3 helpdesk_mgmt models and views.
    'license': 'AGPL-3',
    'depends': ['cb_whatsapp', 'helpdesk_mgmt'],
    'data': [
        'data/cb_whatsapp_template_data.xml',
        'views/helpdesk_ticket_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
}
