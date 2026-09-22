# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Landing Page (Website bridge)',
    'version': '17.0.1.0.0',
    'summary': 'Keeps the CareerBook landing page at "/" even when the '
               'Website app is installed.',
    'description': """
CareerBook Landing / Website bridge
===================================

Without this module, ``cb_landing`` and ``website`` both override the ``/``
route through *sibling* controllers (``CbLandingHome(Home)`` and
``Website(Home)``). Odoo merges sibling leaves into one combined
controller whose MRO order follows module import order, which changes
whenever the installed module set changes — so whichever homepage wins
``/`` can flip between deploys (adding or removing any unrelated module
is enough).

This bridge makes the outcome explicit: a single controller inheriting
``CbLandingHome`` **before** ``Website`` and re-declaring ``/`` with
``website=True``. The CareerBook landing page deterministically serves
``/`` when both apps are installed, while ``website`` pages (menus, blogs,
portal chrome) keep working everywhere else. Setting the system parameter
``cb_landing.enabled`` to ``0`` falls back through ``super()`` to the
standard website homepage.

Auto-installs the moment both ``cb_landing`` and ``website`` are present.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Website',
    'license': 'LGPL-3',
    'depends': ['cb_landing', 'website'],
    'auto_install': True,
    'installable': True,
    'application': False,
}
