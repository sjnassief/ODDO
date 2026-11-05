# -*- coding: utf-8 -*-
"""Post-install branding for the CareerBook theme.

Applies the brand color pair to every company so that transactional email
layouts and PDF document layouts inherit the identity too.

Brand Book p.38 — Navy #002244 (structure) / Teal #00BFA5 (action).
"""

CB_NAVY = "#002244"
CB_TEAL = "#00BFA5"


def post_init_hook(env):
    """Odoo 17 passes a ready ``Environment`` to post-init hooks."""
    for company in env["res.company"].search([]):
        company.write({
            "primary_color": CB_NAVY,
            "secondary_color": CB_TEAL,
        })

    # The invoice options live in data files that cannot be declared in the
    # manifest, because they inherit `account.*` views and this module must
    # also install on a database without Invoicing (see report_views.py).
    # `_register_hook` takes care of every later start.
    from . import report_views
    report_views.load_account_views(env)
