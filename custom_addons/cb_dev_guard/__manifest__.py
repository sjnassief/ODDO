# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Developer Gate',
    'version': '17.0.1.6.2',
    'summary': 'Technical-administrator lock: developer mode, app management, security settings, users and Website; hides that account and orphaned module menus',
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

Limited administrators
----------------------
Settings administrators are administrators, but they are not the technical
administrator. They keep the Settings app, the general settings and the users
list; they lose everything that can undo the protection:

* the **Apps** menu — and every install/uninstall/upgrade path behind it;
* the **Technical** menus (server actions, views, sequences, parameters);
* **Developer mode**, including the "Developer Tools" block of the Settings
  page, which is removed from their screen altogether;
* **creating, deleting and archiving users** (Odoo hides the "New"/"Invite"
  buttons by itself once ``create`` is refused). Everything else about an
  existing account is theirs to edit — name, e-mail, login, password,
  language, company — and they may hand out access rights, but only those
  they hold themselves: one tick above their own level is refused, which is
  what keeps a second technical administrator from appearing;
* the **Website** app, its Settings block and the front-end editor. Note that
  ``website`` makes *every* Settings user a website designer by implying its
  designer group on ``base.group_system``: that implication is moved to the
  technical administrator's group instead.

The policy is reconciled on every server start and every module update
(``models/cb_limited_admin.py``), so a hand-granted group or a re-added
implication does not survive a restart, and no list of logins has to be
maintained: "limited" is the default, the technical administrator is the
exception.

Making somebody an administrator
--------------------------------
Nothing to configure, and no database script: this module ships the group
that *grants* the Settings app — ``cb_dev_guard.group_limited_admin``,
"CareerBook Administrator" (it implies ``base.group_system``, which is what
the Settings app and General Settings require). So, in any project:

    Settings -> Users -> pick the user -> Access Rights tab
             -> Administration -> tick "CareerBook Administrator"

The account can then open Settings (General Settings, Users & Companies) and
stops there: no Apps menu, no Technical menus, no developer mode, no user
creation, deletion or archiving, no Website app, and no access right above
the ones it holds itself — see ``models/cb_limited_admin.py``. Everything
else on the users list is editable, passwords included. Untick the box to
take the level away.

The box is the same in every project because it comes with the image, and it
is not tied to any login: tick it for as many accounts as you like. Only
``me@shadyjad.com`` is outside the limits.

For automated deployments there is an optional shortcut, the variable
``ODOO_CB_ADMINS`` (or the system parameter ``cb_dev_guard.admins``): a list
of logins for which the box is ticked on every boot. Leave it unset and the
module grants nothing by itself — the interface is the normal way.

A database can also be *broken* in ways no policy can express: if the
``base.default_user`` row was deleted while its XML-ID survived, every module
that updates that template (``im_livechat``, ``mail_bot``, ``hr``, …) fails
with "Cannot update missing record 'base.default_user'". The policy recreates
the record the way `base` declares it, so the next install works.

`deploy/check_settings_view.py` replays Odoo's view-inheritance order for the
Settings form from the XML in this repository and fails if any of the xpaths
below stops matching — a view spec that matches nothing breaks the *whole*
Settings page for every user, which is what happened in 17.0.1.6.1.

``GET /cb_dev_guard/whoami`` answers "why does this administrator see
that?": for the account asking, the groups it holds, the state of each guarded
group, the Settings menus it can reach, the users and counts it actually sees,
and whether the actions behind the Settings buttons are readable. Read-only,
restricted to Settings administrators, and it describes nobody but the caller.

Two kill switches bring the database back to stock Odoo without a code
change, and each gives ``base``/``website`` their records back (menus,
access rights, designer implication):

* ``ODOO_CB_LIMITED_ADMIN=0`` in the environment of the service (Railway /
  Render), then restart — no interface needed at all;
* the system parameter ``cb_dev_guard.limited_admin = 0``.

If the account whose login is hard-coded in ``models/cb_tech_admin.py``
cannot be found, the policy applies **nothing** and logs an error: hiding the
Apps, Technical and Website menus behind a group that is empty would hide
them from everybody, technical administrator included.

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
    # `auth_signup` is a bootstrap module (installed in every database): the
    # Settings view below relaxes one of its fields, so it must be there.
    'depends': ['base', 'web', 'base_setup', 'auth_signup'],
    'auto_install': True,
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
    'application': False,
    'data': [
        # The group and the XML overrides load first: the access row below
        # references ``cb_dev_guard.group_tech_admin``.
        'security/cb_dev_guard_security.xml',
        'security/ir.model.access.csv',
        'views/res_config_settings_views.xml',
        'data/limited_admin.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'cb_dev_guard/static/src/dev_gate.scss',
            'cb_dev_guard/static/src/dev_gate.xml',
            'cb_dev_guard/static/src/dev_gate.js',
        ],
    },
}
