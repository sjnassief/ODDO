# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Developer Gate',
    'version': '17.0.1.3.0',
    'summary': 'Technical-administrator lock: developer mode, app management and security settings; hides that account and orphaned module menus',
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

The technical administrator
---------------------------
The gate belongs to **one** account, ``me@shadyjad.com`` — the CareerBook
technical administrator — not to the administrator group:

* only that login can unlock the gate, activate developer mode, install /
  remove / update apps, and rewrite record rules or access rights (the other
  administrators are refused even when they know the database password);
* the account is hidden from every other user, administrators included, by
  a global record rule on ``res.users``, while it keeps seeing everybody;
* its record cannot be written, archived, deleted or renamed from the
  interface by anyone else, and its login is frozen even for itself because
  that login *is* the identity of the gate;
* a debug mode left in a session by another account is cleared on the next
  request.

The login is hard-coded in ``models/cb_tech_admin.py`` on purpose: a config
parameter or a security group would be editable by the very administrators
the protection is meant to stop. Direct server / database access (psql,
the Odoo shell, an ssh session) obviously stands outside this protection —
anybody with those credentials can read or change anything.

Orphaned menus
--------------
It also reconciles the database with the addons path at every boot. A module
excluded from the image (see ``deploy/excluded-addons.txt``) but still marked
*installed* in the database leaves its menus behind while its models are
absent from the registry — clicking one gives the user a raw
``KeyError: 'helpdesk.ticket'``. Those menus are archived, not deleted, so
restoring the module and upgrading it brings them back.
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
        'security/cb_dev_guard_security.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'cb_dev_guard/static/src/dev_gate.scss',
            'cb_dev_guard/static/src/dev_gate.xml',
            'cb_dev_guard/static/src/dev_gate.js',
        ],
    },
}
