# -*- coding: utf-8 -*-
{
    'name': 'CareerBook Theme — Website Login Bridge',
    'version': '17.0.1.0.0',
    'summary': 'Keeps the CareerBook login page branded when the Website app is installed',
    'description': """
CareerBook Theme — Website Login Bridge
========================================

Bridge module: installs itself automatically whenever both
**CareerBook Theme** and **Website** are present (mirrors the pattern used
by ``cb_stock_guard_pos``).

Why this is needed
-------------------
``careerbook_theme`` re-themes ``/web/login`` by inheriting
``web.login_layout`` (see ``careerbook_theme/views/login_templates.xml``).

The ``website`` module *also* inherits ``web.login_layout``
(``website.login_layout``, in ``addons/website/views/website_templates.xml``)
and its override is a ``position="replace"`` on the *entire* body of the
parent template: it swaps the plain card for the full site header, navbar
and footer around a bare login form.

Because both views inherit the same parent, whichever one is combined last
wins outright — there is no ``priority`` value that lets a **sibling**
inheritor "reach into" a replacement performed by another sibling, since by
the time either runs the other's target nodes are simply gone. With the
``website`` app installed, its replacement was landing last and CareerBook's
xpaths silently found nothing to attach to, so the login page fell back to
Odoo's default look wrapped in the site header/footer.

The fix here is structural rather than a priority tweak: this module's view
inherits ``website.login_layout`` **directly**, so Odoo's inheritance engine
(``ir.ui.view._combine``) is guaranteed to apply it immediately after
``website``'s own replacement is merged in, regardless of module load order.
It swaps the site-chrome wrapper for the same branded shell used by the
non-website login page (``careerbook_theme.cb_auth_shell``), so both entry
points render identically.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    # See careerbook_theme/__manifest__.py for why this is deliberately NOT
    # under "Theme": that category is reserved for swappable website visual
    # themes, and being under it gets a module's assets silently stripped
    # from every website bundle it isn't the active `theme_id` for.
    'category': 'Administration',
    'license': 'LGPL-3',
    'depends': ['careerbook_theme', 'website'],
    'data': [
        'views/login_templates.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
}
