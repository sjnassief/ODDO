# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Home Dashboard',
    'version': '17.0.1.0.1',
    'summary': 'A branded landing dashboard showing every installed app, '
               'grouped by area, right after login.',
    'description': """
CareerBook Home Dashboard
=========================

Replaces the bare Discuss/Apps screen that Odoo drops users on after login
with a purpose-built home page that answers "what can I actually do here?"

What it shows
-------------
* **Every application the signed-in user may open**, grouped into business
  areas (Sales, Finance, Operations, People, Services, Marketing, Tools)
  rather than one flat alphabetical grid.
* **Live counters** on the cards that support them, so the dashboard is a
  status board and not just a menu.
* **Search** across every app and sub-menu — typing "invoice" jumps
  straight to it.
* **Favourites** — users pin the apps they use daily to the top.
* **Quick actions** — "New Quotation", "New Invoice", "Open POS" and the
  like, without navigating into the app first.

How it is wired
---------------
The dashboard is an ``ir.actions.client`` action. Setting it as a user's
**Home Action** makes it the page shown after login; a post-install hook
does that for every existing internal user, and new users inherit it from
the default template. Any user can still change their own Home Action back
to something else, so the module is not imposing an irreversible choice.

Access is derived entirely from the user's own menu tree, so a user only
ever sees apps their groups already permit — the dashboard grants no
additional access of its own.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Productivity',
    'license': 'LGPL-3',
    'depends': ['web', 'base_setup'],
    'data': [
        'views/cb_dashboard_actions.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'cb_dashboard/static/src/scss/dashboard.scss',
            'cb_dashboard/static/src/js/dashboard.js',
            'cb_dashboard/static/src/xml/dashboard.xml',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
    'application': False,
    'auto_install': False,
}
