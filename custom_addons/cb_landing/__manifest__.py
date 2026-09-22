# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Landing Page',
    'version': '17.0.1.0.0',
    'summary': 'A branded public landing page served at "/", in front of the '
               'login screen.',
    'description': """
CareerBook Landing Page
=======================

Puts a real marketing front door on the system. Visiting ``/`` no longer
bounces straight to a bare login form — it serves a CareerBook-branded page
explaining who CareerBook is, what the platform does, and what it adds on
top of standard Odoo.

Sections
--------
* **Hero** — positioning line, two CTAs (Request Access / Sign In).
* **What is CareerBook** — the company and the offer.
* **Capabilities** — the business areas the platform covers.
* **CareerBook vs. standard Odoo** — a side-by-side table of everything this
  build adds: Arabic-first UI, the brand system, offline POS, overselling
  protection, automated backups, the home dashboard, and the OCA apps that
  replace Enterprise-only modules.
* **Who it is for** and **How you benefit**.
* **Final CTA** and a branded footer.

Behaviour
---------
* A **sticky top nav** with the logo, section anchors and a persistent
  *Sign In* CTA.
* The **Request Access** button is intentionally inert for now — it opens a
  placeholder modal. Wire it to a real endpoint when the flow is decided.
* **Logged-in users skip the page entirely** and go to their workspace, so
  it never gets in the way of daily work.
* **Fully bilingual layout** — RTL-correct for Arabic.

Opting out
----------
Set the system parameter ``cb_landing.enabled`` to ``0`` to restore Odoo's
default behaviour at ``/`` without uninstalling.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Website',
    'license': 'LGPL-3',
    'depends': ['web'],
    'data': [
        'views/landing_templates.xml',
        'views/landing_assets.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
