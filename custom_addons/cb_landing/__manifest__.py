# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Landing Page',
    'version': '17.0.2.0.0',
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

Single owner of "/"
-------------------
The former ``cb_landing_website`` bridge has been removed and merged in
here. One module, one controller, one declaration of ``/`` — no more
order-dependent flip-flopping between the landing page and the Website
homepage.

Opting out
----------
Set the system parameter ``cb_landing.enabled`` to ``0`` to restore Odoo's
default behaviour at ``/`` without uninstalling.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Website',
    'license': 'LGPL-3',
    # 'website' is a hard dependency on purpose: the single Home controller
    # inherits both web.Home and website.Website so that exactly one leaf
    # controller declares "/". The previous split (cb_landing +
    # cb_landing_website bridge) let two modules declare "/", and the winner
    # depended on module import order — which is what stopped the landing
    # page from showing.
    'depends': ['web', 'website'],
    # NB: in Odoo 17 bundle contents come from the manifest 'assets' dict
    # (or ir.asset records) — NOT from <link>/<script> children of a
    # <template id="assets_...">. The old XML style is silently ignored,
    # which left the landing page completely unstyled.
    'assets': {
        'cb_landing.assets_landing': [
            'careerbook_theme/static/src/scss/cb_fonts.scss',
            'cb_landing/static/src/scss/landing.scss',
            'cb_landing/static/src/js/landing.js',
        ],
    },
    'data': [
        'views/landing_templates.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
