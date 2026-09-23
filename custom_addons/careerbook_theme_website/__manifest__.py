# -*- coding: utf-8 -*-
{
    'name': 'CareerBook Theme — Website Login Bridge',
    'version': '17.0.1.0.0',
    'summary': 'Deprecated shim — login branding moved to cb_landing',
    'description': """
CareerBook Theme — Website Login Bridge (deprecated)
=====================================================

**This module no longer does anything and is kept only so that existing
databases get its old view deleted on update.**

What it used to do
------------------
``careerbook_theme`` re-skinned ``/web/login`` by inheriting
``web.login_layout``. The ``website`` module *also* inherits that template
(``website.login_layout``) with a ``position="replace"`` covering its entire
body, which wiped out the nodes CareerBook's xpaths targeted. This bridge
worked around that by inheriting ``website.login_layout`` directly and
xpath-ing into it::

    <xpath expr="//t[@t-call='website.layout']" position="replace">

Why it was removed
------------------
That xpath pointed at markup owned by the Website app. The Website app moves
that node whenever a site is edited (Odoo copy-on-writes website views on
edit), a theme is applied, or Odoo ships a new point release. As soon as it
moved, view combination raised — at *render* time, not at load time::

    ValueError: Element '<xpath expr="//t[@t-call='website.layout']">'
    cannot be located in parent view

i.e. a hard **500: Internal Server Error** on ``/web/login``,
``/web/signup`` and ``/web/reset_password``, while the landing page and the
rest of the site carried on working — the exact symptom that was reported.

Where login branding lives now
------------------------------
In one view that only touches core's own ``web.login_layout`` root node and
never reaches into another module's markup::

    custom_addons/cb_landing/views/login_templates.xml

``cb_landing`` also ships a post-install hook that deletes this module's old
view (and any website-specific copies of it) from databases that already
have it, so a broken deployment is repaired by updating ``cb_landing``.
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
