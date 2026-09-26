# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Landing & Sign In',
    # 17.0.3.2.1 — auth pages now title themselves correctly (/web/signup and
    # /web/reset_password no longer announce "Sign in — Access your CareerBook
    # workspace"), and the navy field is painted on <body> so it can no longer
    # end in a white band on a short viewport.
    'version': '17.0.3.2.1',
    'summary': 'The public front door: a branded landing page at "/" and the '
               'branded sign-in screen. Works with or without the Website app.',
    'description': """
CareerBook Landing & Sign In
============================

Owns the two pages a visitor sees before they are inside the system:

* the **landing page** at ``/`` (and at the stable URL ``/careerbook``), and
* the **sign-in screen** at ``/web/login`` (plus sign-up / reset password).

Sections of the landing page
----------------------------
* **Hero** — positioning line, two CTAs (Request Access / Sign In).
* **What is CareerBook** — the company and the offer.
* **Capabilities** — the business areas the platform covers.
* **CareerBook enhancements for Odoo Community** — a side-by-side table of
  everything this build adds.
* **Who it is for**, **How you benefit**, final CTA and a branded footer.

Behaviour
---------
* A **sticky top nav** with the logo, section anchors and a persistent
  *Sign In* CTA.
* The **Request Access** button is intentionally inert for now — it opens a
  placeholder modal.
* **Logged-in users skip the page entirely** and go to their workspace.
* **Fully bilingual layout** — RTL-correct for Arabic.

Deliberately independent of the Website app
-------------------------------------------
This module does **not** depend on ``website`` and does not touch any of its
views. That is a correctness requirement, not a preference:

* The previous version depended on ``website`` and its controller inherited
  ``website.Website`` in order to win the ``/`` route. Owning a route by
  winning a controller-MRO race is inherently order-dependent.
* Worse, branding the login screen used to mean xpath-ing *into*
  ``website.login_layout`` (which itself ``position="replace"``-s the whole
  body of ``web.login_layout``). The instant that parent node changed, the
  xpath matched nothing and Odoo raised

      ValueError: Element '<xpath expr="//t[@t-call='website.layout']">'
      cannot be located in parent view

  turning **every** auth page — ``/web/login``, ``/web/signup``,
  ``/web/reset_password`` — into a hard *500: Internal Server Error*, while
  the rest of the site kept working.

So now:

* ``/`` is served from an ``ir.http._dispatch`` hook (see
  ``models/ir_http.py``) instead of from a competing ``/`` controller. Every
  ``ir.http`` override in the MRO runs, so there is no race to lose, and it
  behaves identically whether or not ``website`` is installed.
* The login screen is branded by a single, low-priority inherit of the stock
  ``web.login_layout`` whose xpath targets exist in core and are never
  removed by us. If some other module ever replaces that layout wholesale,
  the worst case is an unbranded login page — never a traceback.

Opting out
----------
Set the system parameter ``cb_landing.enabled`` to ``0`` to restore Odoo's
default behaviour at ``/`` without uninstalling.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Administration',
    'license': 'LGPL-3',
    # NB: NO dependency on `website` — see the note above. `careerbook_theme`
    # supplies the shared auth shell markup and the frontend stylesheet the
    # landing page and the login page both use.
    'depends': ['web', 'careerbook_theme'],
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
        'views/login_templates.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'auto_install': False,
}
