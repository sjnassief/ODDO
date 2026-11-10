# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Developer Gate',
    'version': '17.0.2.1.0',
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

The access policy (17.0.2.0.0)
------------------------------

A Settings administrator is an administrator. Since 17.0.2.0.0 the module
defaults to the **open** policy and only keeps closed the two things it exists
for — plus the one rule the customer asked for:

* the **Apps** menu and the **Technical** menus stay invisible;
* **developer mode** stays locked (the ``?debug=`` parameter, the gate icon);
* **no creating or deleting users** (``ir.model.access`` on ``res.users``).

Everything else is his: every Settings tab, the permissions and groups, the
security configuration, installing and upgrading apps from the Settings page,
and the Website app. ``cb_dev_guard.access_policy = strict`` brings the old
behaviour back (no website groups, no group management, no record-rule
editing, no module operations) without a deploy.

**The bug this fixes.** Saving *Settings → Sales* answered

    Access Error — CareerBook developer gate
    Developer mode and app management are locked, and only the technical
    administrator can unlock them.

because every Settings tab can install the module behind an option, and
``ir.module.module.button_*`` refused everybody but the technical
administrator. In ``open`` mode installing and upgrading are allowed for a
Settings administrator; **uninstalling** an app stays in the technical
administrator's hands, and the Apps menu stays hidden either way, so the
install path is only reachable through the Settings page the administrator is
supposed to use.

Opening the policy also means the strict policy's clean-up is not applied any
more: a database that was running ``strict`` gets the Website designer
implication back on the Settings group at the next boot
(``_cb_step_open_permissions``). Technical Features (``base.group_no_one``)
is deliberately not handed out again — that is the developer interface.

The expense section (17.0.2.1.0)
-------------------------------

A Settings administrator could not open *Expenses → Expense Reports*:

    Access Error
    Sorry, Mariam (id=6) doesn't have 'read' access to: - User (res.users)

Two causes, both fixed here.

**The menu is declared for other groups.** ``hr_expense`` offers it to
``account.group_account_user`` and ``hr_expense.group_hr_expense_team_approver``,
and an administrator holds neither. The new group **Expenses for
Administrators** implies those and the expense manager, so one tick on the user
form opens the section. It is granted at every server start to the accounts
named in ``hooks.py`` (``mariam``, ``efraim``/``ephraim``), and to *every*
Settings administrator when ``cb_dev_guard.expenses_every_admin`` is ``1``.

**The record rule was enforcing on read.** Hiding ``me@shadyjad.com`` from
reads made an ``AccessError`` appear in every list that draws the user behind a
row — the activity on an expense report, the avatar of a salesperson,
``create_uid`` on any record — because Odoo reads *the user*, not the users
list. The rule now only enforces on write and unlink; the account is kept out
of the users list by the flag the *Users* action carries, which
``res.users.search`` honours only for callers that ask for it. ``browse`` and
``read`` are untouched, so a row that points at the account still resolves.

The technical administrator
----------------------------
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
-----------------------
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
---------------------------------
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

Three repairs learned from a production deploy log (17.0.1.7.0)
----------------------------------------------------------------
* **The revoked-groups step never ran.** ``groups.mapped('complete_name')``
  raised ``KeyError`` — ``res.groups`` spells that field ``full_name``;
  ``complete_name`` belongs to ``ir.ui.menu``. The error was raised while the
  log line was being formatted, i.e. *before* the write that strips the group,
  so every boot logged "step 'revoked_groups' … failed" and nothing was ever
  revoked. The names go through ``_group_names()`` now, and the write happens
  before the log line so a formatting mistake can never skip it again.
* **The Customer Account field could keep Settings unsavable.**
  ``auth_signup`` (and ``sale``, ``website``) declare ``auth_signup_uninvited``
  as ``required="True"``, and the client refuses to save while a required field
  has no value — ``Invalid fields: Customer Account`` on every tab, because the
  whole Settings page is one record. Odoo reads that value from the system
  parameter ``auth_signup.invitation_scope`` without validating it, so a stored
  value the selection cannot display used to reach the client untouched. The
  parameter is repaired to ``b2c`` when it holds something else, and
  ``default_get`` refuses to hand the client an unusable value even if the
  parameter is edited back by hand.
* **Attachments survive a deploy without a volume.** When the data directory
  is not on its own filesystem (no mounted volume — the platform then starts
  every deploy with an empty filestore), the policy switches
  ``ir_attachment.location`` to ``db``: new uploads and compiled assets are
  stored in Postgres, so they are not lost. Attachments still on disk are
  copied in a batch per boot. Nothing is changed when a volume *is* mounted,
  and ``ODOO_CB_ATTACHMENTS=file`` keeps the old behaviour.
* **The deploy's own safety nets never ran.** ``deploy/filestore_check.py`` and
  ``deploy/asset_check.py`` died with ``ModuleNotFoundError: No module named
  'odoo'`` on every boot (Python adds ``/opt/odoo/deploy`` to ``sys.path``, not
  ``/opt/odoo``), so a wiped filestore was never repaired and a broken CSS
  bundle was never reported. Both bootstrap ``sys.path`` themselves and the
  entrypoint exports ``PYTHONPATH=/opt/odoo``. That is also what makes the
  current deployment work **without a mounted volume**: the boot pass deletes
  the attachment rows whose file is gone, so ``/web/image`` and the CSS bundles
  rebuild instead of answering 500. Uploaded files still only survive a
  *deploy* when a Volume is mounted at the data directory.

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

Two defects this database could not shake off (17.0.1.8.0)
----------------------------------------------------------------

**"A css error occured, using an old style to render this page."** A red band
on top of every report — the document layout preview, and every PDF. The report
stylesheet bundle lists ``web/static/asset_styles_company_report.scss``, which
is not a file of the source tree: ``web`` keeps it in an ``ir.attachment`` and
``res.company._get_asset_style_b64()`` derives its content from the companies'
document layout. Without a volume the deploy wipes the filestore, so the file
under that attachment disappears; ``deploy/filestore_check.py`` then deleted the
row as well, and Odoo served its fallback stylesheet. Since 17.0.1.8.0

* the boot rewrites that attachment from the database
  (``models/cb_limited_admin.py``, step ``report_style``), restores its xml id
  (``web.asset_styles_company_report``) and drops the compiled bundles;
* ``deploy/filestore_check.py`` never deletes an attachment whose URL is a
  stylesheet/script source, only compiled ``/web/assets/...`` bundles.

**"Invalid fields: Customer Account."** Every save of the Settings page was
refused, on every tab. The field ``auth_signup_uninvited`` is declared
``required="True"`` by ``auth_signup`` and again by ``sale``, and ``website``
turns it into a computed field — so ``default_get`` alone could not fill it, and
the web client refuses to save a record that has a required field empty, whether
that field is on screen or not (``record.js``, ``_checkValidity``). Since
17.0.1.8.0 ``res.config.settings`` gives the field a value in ``default_get``,
in ``onchange`` and in ``create`` (``models/res_config_settings.py``), which is
the only place that can put one in the record the client checks. Patching the
arch was the previous attempt and could not work: Odoo applies an
``attributes`` spec to a single node, and the xpath's ``| //form`` alternative
matched the form root itself.

The Settings page is also **whole** again: the "Invite New Users" box and the
"Default Access Rights" block are no longer hidden from a limited
administrator. Nothing is weakened by that — creating or deleting a user is
refused by the access rights (``security/cb_dev_guard_security.xml``), which is
where it belongs.

Adding a language failed with `int('')` (17.0.1.8.1)
-----------------------------------------------------

Settings → Translations → *Add Languages* returned a bare ``RPC_ERROR``:

    File "/opt/odoo/odoo/tools/translate.py", line 767, in __iter__
    'res_id': int(line_number),
    ValueError: invalid literal for int() with base 10: ''

The traceback names no module, because the failing file is one of the **.po files
of the installed modules**, read by ``_load_module_terms``. Odoo's
``PoFileReader`` computes ``int(line_number)`` for a ``code:`` reference, the line
being what polib parsed after the last colon — and Odoo's own files always write
``code:addons/…/file.py:0``. Two of ours (``cb_accounting`` and ``cb_analytics``,
222 references) were written without that suffix, so no language could be
installed at all, and the same reader is what serves the web client's
translations. Fixed there; the 27 accounting menu labels that were referenced as
``code:`` (a database field is imported as ``model:ir.ui.menu,name:<xmlid>``, not
as code) were rewritten too, so Arabic menus actually translate.
``deploy/check_translations.py`` and ``test_translation_files_can_be_loaded`` now
refuse a ``.po`` Odoo cannot read.

`t-field` on a table cell aborts the whole template (17.0.1.8.2)
-----------------------------------------------------------------

The Compact document layout shipped its footer as

    <td class="cb_footer_text" t-field="company.report_footer"/>

and Odoo refuses that in `ir_qweb._compile_directive_field`
(`odoo/addons/base/models/ir_qweb.py`):

    AssertionError: QWeb widgets do not work correctly on 'td' elements
    Template: careerbook_theme.external_layout_cb_compact
    Path: /t/div[3]/table/tr/td[1]

A widget renders markup *inside* the node and the parser would not accept
`td > td`, so the value has to live one node deeper — `<td><span t-field=.../></td>`.
The assertion is raised while the template is compiled, i.e. *before* any record
is read: *Configure your document layout* and every invoice PDF using that layout
died, for every company. `deploy/check_report_views.py` gained a `field widgets`
section that mirrors Odoo's list of forbidden tags (`table`, `tr`, `td`, `li`,
`ul`, …) over every `custom_addons/**.xml`, and
`test_field_widgets_are_never_on_a_table_element` keeps it honest.

Orphaned menus
---------------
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
    # `auth_signup` is a bootstrap module (installed in every database) and it
    # owns `auth_signup_uninvited`, the field `models/res_config_settings.py`
    # keeps non-empty so the Settings page can be saved.
    # ``hr_expense`` and ``account`` are hard dependencies since 17.0.2.1.0:
    # the *Expenses for Administrators* group implies groups declared by
    # them, and an implied id of a module that is not installed fails at
    # load. Both are installed on every database this module runs on.
    'depends': ['base', 'web', 'base_setup', 'auth_signup', 'hr_expense'],
    'auto_install': True,
    'uninstall_hook': 'uninstall_hook',
    # Grants the expense group to the accounts named in `hooks.py`; without it
    # the fix would depend on somebody remembering to tick a box.
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'data': [
        # The group and the XML overrides load first: the access row below
        # references ``cb_dev_guard.group_tech_admin``.
        'security/cb_dev_guard_security.xml',
        'security/cb_expenses_for_admins.xml',
        'security/ir.model.access.csv',
        'views/res_config_settings_views.xml',
        'views/res_users_views.xml',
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
