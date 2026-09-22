# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Developer Gate',
    'version': '17.0.1.1.0',
    'summary': 'Password gate for app install/remove/update and developer mode',
    'description': """
CareerBook Developer Gate
=========================

Locks two things behind a password:

* **App management** — installing, removing or updating apps from the UI
  (Apps buttons, confirm dialogs, Settings module toggles). Every UI path
  ends on ``ir.module.module.button_*``, which is guarded here.
* **Developer mode** — the ``?debug=`` URL parameter no longer activates
  debug unless the gate is unlocked (turning debug OFF always works).

The password is **the database password** the server runs with
(``db_password`` — on Railway/Render this is the ``DB_PASSWORD`` /
``DATABASE_URL`` value). It is never stored in the Odoo database: it is
read live from the server configuration and compared in constant time, so
changing the platform's database password changes the gate password
automatically.

Unlocking happens from the lock icon in the top bar and lasts for a
limited session window (``cb_dev_gate.ttl_minutes``, default 120), with a
cooldown after repeated wrong attempts. Uninstalling or disabling this
module is itself a gated operation, and it auto-installs wherever ``web``
is installed, so the protection cannot be quietly forgotten.

Command-line runs (``odoo-bin -i/-u`` used by the deploy entrypoint) carry
no HTTP request and are never blocked.
""",
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Hidden',
    'license': 'LGPL-3',
    'depends': ['base', 'web'],
    'auto_install': True,
    'installable': True,
    'application': False,
    'data': [
        'security/ir.model.access.csv',
    ],
    'assets': {
        'web.assets_backend': [
            'cb_dev_guard/static/src/dev_gate.scss',
            'cb_dev_guard/static/src/dev_gate.xml',
            'cb_dev_guard/static/src/dev_gate.js',
        ],
    },
}
