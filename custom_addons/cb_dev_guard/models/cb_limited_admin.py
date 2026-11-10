# -*- coding: utf-8 -*-
"""Keep the limited administrators limited, boot after boot.

What a "limited administrator" is
---------------------------------
Everybody in Odoo's **Settings** group except the technical administrator
(``me@shadyjad.com``). They keep the Settings app, the general settings and
the users list; they keep *none* of the switches that can undo the gate:

* no Apps menu, no module install/uninstall/upgrade (``ir_module_module``
  refuses those for anybody but the technical administrator already),
* no Technical menus,
* no user creation or deletion (enforced through ``ir.model.access``),
* no group assignment and no password reset on somebody else
  (``models/res_users.py``), and no group creation or rewriting of the
  groups that hand out power (``models/res_groups.py``),
* no Website app, no website settings, no front-end editor.

How somebody becomes one
------------------------
This module also *grants* the app. The group ``group_limited_admin``
("CareerBook Administrator") implies ``base.group_system``, so ticking it on
the user form — Settings → Users → Access Rights → Administration — is all
there is to it, and every limit below applies from then on. The box ships with
the module, so every project gets it without any configuration.

``ODOO_CB_ADMINS`` / the ``cb_dev_guard.admins`` parameter are an optional
shortcut for automated deployments: when set, ``_cb_step_admins`` ticks the box
for the listed logins on every boot. When they are empty — the default —
nothing is granted and nothing is logged.

Why this file exists
--------------------
Half of that can be written in XML, but three things cannot, because they
depend on whether *other* modules are installed and because other modules
rewrite them:

1. ``website`` implies its designer group on ``base.group_system``::

       <record id="base.group_system" model="res.groups">
           <field name="implied_ids" eval="[(4, ref('website.group_website_designer'))]"/>
       </record>

   so **every** Settings user is a website designer, whatever the group
   screen says — and ``has_group`` answers True through implication. The
   implication is therefore removed and given to ``group_tech_admin``
   instead: the technical administrator keeps the Website app, everybody
   else loses it (menus, settings block, front-end editor *and* the write
   access rights on ``website``, which come from the designer group).

2. The Website app menu is declared with ``groups="base.group_user"``, i.e.
   visible to **every internal user**. It is re-pointed to
   ``group_tech_admin`` here because this module does not (and must not)
   depend on ``website``.

3. Membership: the technical administrator is not configured anywhere, it
   is the login in ``models/cb_tech_admin.py``. This file keeps exactly that
   account in ``group_tech_admin`` and strips the revoked groups from
   everybody else — which also undoes a hand-added membership on the next
   server start.

Fail-safe rules (learned the hard way)
--------------------------------------
Hiding a menu behind a group that ends up **empty** hides it from everybody,
including the technical administrator — a self-inflicted lock-out. And a
policy that raises while loading a data file aborts ``-u``, which leaves the
database half-updated. Therefore:

* if the technical administrator account cannot be found, **nothing** is
  touched and an error says why (see ``0.`` below);
* each step runs isolated: one failing step is logged and the others still
  apply, so the menu hiding can never be the *consequence* of a crash;
* the data file calls :meth:`cb_apply_safe`, which swallows exceptions;
* two kill switches put everything back, without a code change and without
  the web interface: the environment variable ``ODOO_CB_LIMITED_ADMIN=0``
  (set it in Railway/Render and restart) or the system parameter
  ``cb_dev_guard.limited_admin`` set to ``0``.

Nothing here deletes data: group membership and menu visibility are
reconciled, not destroyed. Putting a user back into a revoked group by hand
works until the next boot; give them ``group_tech_admin`` instead if they
really need the power.
"""

import logging
import os

from odoo import Command, api, models
from odoo.osv import expression
from odoo.tools import config

from ..hooks import restore_original_records
from .cb_tech_admin import TECH_ADMIN_LOGIN, is_open_policy, tech_admin_ids

_logger = logging.getLogger(__name__)

TECH_ADMIN_GROUP = 'cb_dev_guard.group_tech_admin'

#: The group that *grants* the Settings app (through ``Access Rights``) and is
#: limited by the rest of this file. Ticking it on a user is the whole
#: "make somebody an administrator" procedure.
LIMITED_ADMIN_GROUP = 'cb_dev_guard.group_limited_admin'
SYSTEM_GROUP = 'base.group_system'

#: The group ``website`` implies on ``base.group_system``; moved to us.
WEBSITE_DESIGNER_GROUP = 'website.group_website_designer'

#: Groups taken away from every user but the technical administrator.
REVOKED_GROUPS = (
    'base.group_no_one',                        # Technical menus
    'website.group_website_designer',           # Website app, settings, editor
    'website.group_website_restricted_editor',  # front-end editor
)

#: The Settings app itself. It must stay reachable by every Settings
#: administrator: the policy hides the Apps menu, and a menu that happens to
#: be *nested under* the Apps menu would disappear with it — which is how the
#: Settings app vanished from a customer database that had re-parented it.
SETTINGS_MENU = 'base.menu_administration'

#: Menus that must only be reachable by the technical administrator.
TECH_ADMIN_ONLY_MENUS = (
    ('base.menu_management', 'Apps'),
    ('base.menu_custom', 'Technical'),
    ('website.menu_website_configuration', 'Website'),
)

#: Kill switches: environment first (reachable from the hosting dashboard),
#: then a system parameter (reachable from the interface or from SQL).
POLICY_PARAM = 'cb_dev_guard.limited_admin'
POLICY_ENV_VAR = 'ODOO_CB_LIMITED_ADMIN'
_SWITCHED_OFF = ('0', 'false', 'off', 'no', 'disabled')

#: Optional bulk provisioning, *not* the normal way to add an administrator:
#: the group is ticked by hand on the user form. These two sources exist for
#: automated deployments (a login list in the environment of the service —
#: ``ODOO_CB_ADMINS=…`` — and/or in the system parameter
#: ``cb_dev_guard.admins``); both are read on every boot, both are empty by
#: default, and an empty list does nothing at all.
ADMINS_PARAM = 'cb_dev_guard.admins'
ADMINS_ENV_VAR = 'ODOO_CB_ADMINS'

#: Accounts Odoo creates for its own machinery. They are never part of the
#: policy: ``default`` is the template every new internal user is copied from
#: (and `website` gives it its designer group), so stripping it here would be
#: undone by the next settings save. New users are cleaned at creation time
#: instead — see ``cb_strip_revoked_groups``.
SYSTEM_LOGINS = ('public', 'default', 'portaltemplate', '__system__')

#: Where ``ir_attachment`` keeps the bytes: ``file`` (the data directory) or
#: ``db`` (Postgres). Read by ``IrAttachment._storage()``.
ATTACHMENT_LOCATION_PARAM = 'ir_attachment.location'

#: ``file`` / ``db``: force the attachment storage instead of detecting it.
ATTACHMENTS_ENV_VAR = 'ODOO_CB_ATTACHMENTS'

#: How many attachments are copied into the database per boot when the storage
#: is switched (the rest continue on the next boot, nothing is lost).
ATTACHMENTS_MIGRATE_LIMIT = 500

#: The company-styles stylesheet ``web.report_assets_common`` expects. It is
#: **not** a file on disk: ``addons/web/data/report_layout.xml`` creates an
#: ``ir.attachment`` with this URL and ``res.company._get_asset_style_b64()``
#: (``addons/web/models/models.py``) keeps its content in sync with the document
#: layout of the companies. Losing it breaks every report — see
#: ``_cb_step_report_style``.
REPORT_STYLE_ASSET_URL = 'web/static/asset_styles_company_report.scss'

#: XML id of that attachment, as declared by ``web``.
REPORT_STYLE_ASSET_XMLID = 'web.asset_styles_company_report'

#: The template every new internal user is copied from. Odoo declares it in
#: ``base/data/res_users_data.xml`` and dozens of modules keep updating it, so
#: a database where the row was hard-deleted cannot install anything that
#: touches it ("Cannot update missing record 'base.default_user'").
DEFAULT_USER_XMLID = 'base.default_user'


def _configured_admin_logins(env):
    """Logins that must be limited administrators, from the env and the param."""
    raw = [
        os.environ.get(ADMINS_ENV_VAR) or '',
        env['ir.config_parameter'].sudo().get_param(ADMINS_PARAM, '') or '',
    ]
    logins = set()
    for chunk in raw:
        for item in str(chunk).replace(';', ',').replace('\n', ',').split(','):
            item = item.strip().lower()
            if item:
                logins.add(item)
    return logins


def _is_system_login(login):
    return (login or '').strip().lower() in SYSTEM_LOGINS


def _group_names(groups):
    """Readable names of ``res.groups`` records, whatever the Odoo version.

    ``res.groups`` spells it ``full_name``; **``complete_name`` is a field of
    ``ir.ui.menu``**, not of groups. ``groups.mapped('complete_name')`` raised
    ``KeyError: 'complete_name'`` inside ``_cb_step_revoked_groups`` — before
    the ``write`` that strips the group — so from 17.0.1.5.0 until 17.0.1.7.0
    the step logged
    "step 'revoked_groups' … failed; continuing with the remaining steps" on
    every boot and **never revoked anything**. Reading the name through this
    helper keeps the log line from being able to break the step again.
    """
    if not groups:
        return []
    field = 'full_name' if 'full_name' in groups._fields else 'name'
    return sorted(name for name in groups.mapped(field) if name)


def _data_dir_is_persistent():
    """Is the data directory on its own filesystem, i.e. a mounted volume?

    ``odoo`` compares nothing for us: a container without a volume keeps the
    filestore inside its own (ephemeral) layer, so every deploy starts empty.
    Comparing the device of the data directory with the one of ``/`` is the
    cheapest way to tell the two apart. When unsure, answer "persistent": the
    policy must not switch a database's storage on a guess.
    """
    if config['test_enable']:
        return True                      # never switch a test database
    data_dir = config['data_dir']
    if not data_dir:
        return True
    try:
        return os.stat(data_dir).st_dev != os.stat('/').st_dev
    except OSError:
        return True


def _write_then_log(user, extra, message, args):
    """Strip ``extra`` from ``user`` first, then log. Never the other way round.

    A log line is formatted eagerly; a mistake in it must not be able to skip
    the ``write`` that follows it (that is exactly how the revoked-groups step
    stopped working without anybody noticing).
    """
    user.write({'groups_id': [Command.unlink(group.id) for group in extra]})
    _logger.info(message, *args)


def _policy_switched_off(env):
    """``'environment'`` / ``'parameter'`` when the policy is disabled."""
    if (os.environ.get(POLICY_ENV_VAR) or '').strip().lower() in _SWITCHED_OFF:
        return 'environment'
    value = env['ir.config_parameter'].sudo().get_param(POLICY_PARAM, '1')
    if str(value).strip().lower() in _SWITCHED_OFF:
        return 'parameter'
    return False


class CbLimitedAdmin(models.AbstractModel):
    _name = 'cb.limited.admin'
    _description = 'Limited administrator policy'

    # ------------------------------------------------------------------
    # Three entry points: the data file (<function>) for every module
    # install/update, _register_hook for every server start, and the shell
    # for a manual repair.
    # ------------------------------------------------------------------
    def _register_hook(self):
        super()._register_hook()
        try:
            self.sudo().cb_apply()
        except Exception:
            # Housekeeping must never keep the registry from loading.
            _logger.exception(
                "cb_dev_guard: could not apply the limited-administrator policy")

    @api.model
    def cb_apply_safe(self):
        """``cb_apply`` that never raises — this is what the data file calls.

        An exception inside a ``<function>`` aborts ``-u cb_dev_guard``, i.e.
        interrupts a deployment half-way. The policy is housekeeping: it must
        not be able to do that.
        """
        try:
            return self.sudo().cb_apply()
        except Exception:
            _logger.exception(
                "cb_dev_guard: the limited-administrator policy failed; the "
                "database is left as it was for this step. Set %s=0 in the "
                "environment to switch the policy off entirely.",
                POLICY_ENV_VAR)
            return {}

    @api.model
    def cb_apply(self):
        """Make the database match the policy. Idempotent, cheap when clean.

        Returns a dict describing what was changed (empty when the database
        was already correct), which is what the tests assert on.
        """
        env = self.env

        # 0. kill switch: give the records back and stop touching anything
        off = _policy_switched_off(env)
        if off:
            restored = self.cb_restore()
            if restored:
                _logger.warning(
                    "cb_dev_guard: the limited-administrator policy is switched "
                    "off by the %s; restored: %s",
                    off, ", ".join(sorted(restored)))
            return restored

        group = env.ref(TECH_ADMIN_GROUP, raise_if_not_found=False)
        if not group:
            # Module not fully loaded yet (or base half-installed).
            return {}

        # The technical administrator is the only account the policy trusts.
        # Without it, hiding the Apps/Technical/Website menus would hide them
        # from *everybody*: refuse to touch anything and say why.
        tech_ids = set(tech_admin_ids(env))
        if not tech_ids:
            _logger.error(
                "cb_dev_guard: no account with the login %r — the "
                "limited-administrator policy is NOT applied, because the Apps, "
                "Technical and Website menus are only offered to that account "
                "and the database would be locked out. Create it (or fix the "
                "hard-coded login in models/cb_tech_admin.py), or set %s=0 to "
                "switch the policy off on purpose.",
                TECH_ADMIN_LOGIN, POLICY_ENV_VAR)
            return {}

        changes = {}
        steps = (
            # Before anything else: every later step (and every module install)
            # assumes the default-user template exists.
            ('default_user', self._cb_step_default_user),
            ('customer_account', self._cb_step_customer_account),
            ('attachment_storage', self._cb_step_attachment_storage),
            ('report_style', self._cb_step_report_style),
            ('members', lambda: self._cb_step_members(group, tech_ids)),
            ('open_permissions', self._cb_step_open_permissions),
            ('website_groups', self._cb_step_website_groups),
            ('admins', self._cb_step_admins),
            ('revoked_groups', lambda: self._cb_step_revoked_groups(tech_ids)),
            ('res_users_access', self._cb_step_users_access),
            # The expense section: a group that opens it, and the group on the
            # accounts that run the expense cycle. Idempotent, so a restart
            # that finds them already ticked changes nothing.
            ('expense_admins', self._cb_step_expense_admins),
            ('settings_menu', self._cb_step_settings_menu),
            ('menus', lambda: self._cb_step_menus(group)),
            ('settings_visible', lambda: self._cb_verify_settings_visible(tech_ids)),
        )
        for label, step in steps:
            try:
                outcome = step()
            except Exception:
                # One bad step must not cost the others — and above all it
                # must not abort a deployment.
                _logger.exception(
                    "cb_dev_guard: step %r of the limited-administrator policy "
                    "failed; continuing with the remaining steps", label)
                continue
            if outcome:
                changes[label] = outcome

        if changes:
            # load_menus() and has_group() are ormcached per user: without
            # this the old visibility survives until the next restart.
            env.registry.clear_cache()
            _logger.info(
                "cb_dev_guard: limited-administrator policy applied: %s "
                "(technical administrator: %s)",
                ", ".join(sorted(changes)), ", ".join(sorted(
                    env['res.users'].sudo().browse(sorted(tech_ids)).mapped('login'))))
        return changes

    # ------------------------------------------------------------------
    # Steps (each one idempotent and cheap when the database is clean)
    # ------------------------------------------------------------------
    def _cb_step_default_user(self):
        """Recreate ``base.default_user`` when its row was deleted.

        Base declares that template in ``base/data/res_users_data.xml`` and
        dozens of modules keep *updating* it (``im_livechat``, ``mail_bot``,
        ``hr``, ``account``, …). Delete the row while its XML-ID survives and
        every one of those updates aborts with::

            Exception: Cannot update missing record 'base.default_user'

        which is what made ``im_livechat`` — a dependency of ``cb_no_chatbot``
        — impossible to install, and what silently left every new user without
        default groups (``res.users._default_groups`` reads that template).

        Repaired from code, not from a database script: the record is created
        the way base declares it, the XML-ID is pointed back at it, and the
        groups the other modules own are re-added by their next update.
        """
        env = self.env
        data = env['ir.model.data'].sudo()
        users = env['res.users'].sudo().with_context(active_test=False)
        xid = data.search([
            ('module', '=', 'base'),
            ('name', '=', 'default_user'),
            ('model', '=', 'res.users'),
        ], limit=1)
        if xid and xid.res_id and users.browse(xid.res_id).exists():
            return False

        template = users.search([('login', '=', 'default')], limit=1)
        if not template:
            template = users.create({
                'name': 'Default User Template',
                'login': 'default',
                'active': False,
                # base/security/base_groups.xml gives the template this group;
                # the rest come from the modules that own them.
                'groups_id': [Command.set([env.ref('base.group_user').id])],
            })
        if xid:
            xid.write({'res_id': template.id})
        else:
            data.create({
                'module': 'base',
                'name': 'default_user',
                'model': 'res.users',
                'res_id': template.id,
                'noupdate': True,
            })
        _logger.warning(
            "cb_dev_guard: %s was missing (its XML-ID pointed at a deleted "
            "row) — recreated as user %s. Modules that keep updating that "
            "template re-add their own groups on their next update.",
            DEFAULT_USER_XMLID, template.id)
        return template.id

    def _cb_step_customer_account(self):
        """``auth_signup.invitation_scope`` must hold a value the field accepts.

        ``res.config.settings.default_get`` reads that parameter **as-is** as
        soon as the row exists (``get_param(key, field.default(self))`` only
        falls back when the row is *missing*), and the Settings page turns a
        value it cannot use into an empty *Customer Account* radio. That field
        is ``required="True"`` in ``auth_signup``, ``sale`` and ``website``, so
        the web client refuses **every** save of the Settings page with

            Invalid fields: Customer Account

        — for every account, on every tab, because the whole Settings view is
        one record (see ``web/static/src/webclient/settings_form_view``).
        Repairing the stored value here removes the cause; the
        ``default_get`` override in ``models/res_config_settings.py`` makes
        sure an empty value can never come back.
        """
        settings = self.env['res.config.settings']
        field = settings._fields.get('auth_signup_uninvited')
        parameter = getattr(field, 'config_parameter', None) if field else None
        if not parameter:
            return False                 # auth_signup is not installed
        selection = field.selection
        if callable(selection):          # a dynamic selection, e.g. from website
            selection = selection(settings)
        allowed = tuple(key for key, _label in selection)
        params = self.env['ir.config_parameter'].sudo()
        rows = params.search([('key', '=', parameter)])
        if not rows:
            return False                 # the field default applies, nothing to fix
        value = (rows[0].value or '').strip()
        if value in allowed:
            return False
        replacement = 'b2c' if 'b2c' in allowed else (allowed[0] if allowed else 'b2c')
        params.set_param(parameter, replacement)
        _logger.warning(
            "cb_dev_guard: system parameter %r held %r, which the required "
            "'Customer Account' field cannot display — reset to %r. A value "
            "like that makes every Settings save fail with "
            "'Invalid fields: Customer Account'.",
            parameter, value, replacement)
        return '%r -> %s' % (value, replacement)

    def _cb_step_attachment_storage(self):
        """Keep the attachments in Postgres when there is no volume to keep them.

        A deployment without a mounted volume starts every deploy with an empty
        data directory: the ``ir_attachment`` rows survive in Postgres, the
        bytes do not, and every ``/web/image`` and compiled bundle answers 500
        (the filestore repair in ``deploy/filestore_check.py`` deletes those
        rows, which stops the errors but obviously not the loss).

        ``IrAttachment._storage()`` reads ``ir_attachment.location``: with
        ``db`` the bytes go into the ``db_datas`` column instead of the data
        directory, so uploads and compiled assets survive a deploy — at the
        price of database size, which is the right trade when there is nowhere
        else to put them.

        Nothing happens when a volume *is* mounted (Odoo's default storage is
        kept), and ``ODOO_CB_ATTACHMENTS=file`` forces the old behaviour. The
        step also finishes the copy of whatever is still on disk, a batch per
        boot, so switching storage never loses a file.
        """
        params = self.env['ir.config_parameter'].sudo()
        forced = (os.environ.get(ATTACHMENTS_ENV_VAR) or '').strip().lower()
        current = (params.get_param(
            ATTACHMENT_LOCATION_PARAM, 'file') or 'file').strip()

        if forced == 'file':
            if current == 'file':
                return False
            params.set_param(ATTACHMENT_LOCATION_PARAM, 'file')
            _logger.warning(
                "cb_dev_guard: %s=file — attachments back on the data "
                "directory; existing database-stored files are left alone.",
                ATTACHMENTS_ENV_VAR)
            return 'db -> file'

        outcome = False
        if current != 'db':
            if forced != 'db' and _data_dir_is_persistent():
                return False             # a volume holds the files: do nothing
            params.set_param(ATTACHMENT_LOCATION_PARAM, 'db')
            _logger.warning(
                "cb_dev_guard: the data directory is not on a mounted volume, "
                "so every deploy would lose the uploaded files — storing "
                "attachments in the database instead (%s = 'db'). Set %s=file "
                "to keep them on disk anyway, or mount a volume at the data "
                "directory.",
                ATTACHMENT_LOCATION_PARAM, ATTACHMENTS_ENV_VAR)
            outcome = 'file -> db'

        migrated = self._cb_migrate_attachments_to_db()
        if migrated:
            return '%s (%s migrated)' % (outcome or 'still on disk', migrated)
        return outcome

    def _cb_migrate_attachments_to_db(self):
        """Copy the attachments that are still on disk into the database.

        ``force_storage()`` would do it in one go, but it aborts on the first
        missing file — and a half-wiped filestore is exactly the situation this
        runs in. One savepoint per attachment instead: what is still readable
        is preserved, what is gone is skipped (Pass 1.4 deletes those rows).
        """
        attachments = self.env['ir.attachment'].sudo().search(
            [('store_fname', '!=', False)], order='id',
            limit=ATTACHMENTS_MIGRATE_LIMIT + 1)
        if not attachments:
            return 0
        todo, remaining = attachments[:ATTACHMENTS_MIGRATE_LIMIT], \
            attachments[ATTACHMENTS_MIGRATE_LIMIT:]
        migrated = 0
        for attachment in todo:
            # After a deploy the filestore is empty and every file is missing:
            # skip those rows instead of raising once per attachment (Pass 1.4
            # deletes them). Only what really is on disk is worth copying.
            if not os.path.exists(attachment._full_path(attachment.store_fname)):
                continue
            try:
                with self.env.cr.savepoint():
                    attachment.write({'datas': attachment.datas})
            except Exception:                # noqa: BLE001 — one file, not the step
                _logger.warning(
                    "cb_dev_guard: attachment %s (%s) could not be moved into "
                    "the database; it stays on disk.",
                    attachment.id, attachment.name)
                continue
            migrated += 1
        if remaining:
            _logger.info(
                "cb_dev_guard: %s attachment(s) still on disk — the next boot "
                "continues (limit: %s per boot, see ATTACHMENTS_MIGRATE_LIMIT).",
                len(remaining), ATTACHMENTS_MIGRATE_LIMIT)
        return migrated

    def _cb_step_report_style(self):
        """Give ``web.report_assets_common`` back the stylesheet it needs.

        The bundle lists ``web/static/asset_styles_company_report.scss``
        (``addons/web/__manifest__.py``), a path that is **not** part of the
        source tree: ``addons/web/data/report_layout.xml`` creates an
        ``ir.attachment`` with that URL, and ``res.company._get_asset_style_b64``
        fills it with the SCSS generated from the companies' document layout.

        On a deployment without a volume that attachment is exactly as fragile
        as an upload — and worse, ``deploy/filestore_check.py`` deletes the row
        (its URL does not start with ``/web/assets/``, so it was classified as
        an upload) and ``res.company._update_asset_style()`` never recreates it,
        because it starts with ``env.ref(...)`` and gives up when the xml id is
        gone. From then on the stylesheet bundle cannot be compiled and Odoo
        serves its fallback:

            A css error occured, using an old style to render this page

        — a red band on top of the document layout preview and of **every**
        report, PDFs included (``assetsbundle.py``, ``Bundle.css``).

        The content is derived from the database, so it can simply be rebuilt:
        re-create the row (and its xml id) when it is gone, rewrite the bytes
        when they are unreadable, and drop the compiled bundles so the next page
        view serves a clean stylesheet. Runs after ``attachment_storage``, i.e.
        with ``ir_attachment.location`` already on ``db``.
        """
        env = self.env
        attachments = env['ir.attachment'].sudo()

        try:
            datas = env['res.company'].sudo()._get_asset_style_b64()
        except Exception:                    # noqa: BLE001 — one step, not the boot
            _logger.warning(
                "cb_dev_guard: could not regenerate %s (res.company."
                "_get_asset_style_b64 failed) — the reports keep Odoo's "
                "fallback stylesheet.", REPORT_STYLE_ASSET_URL)
            return False
        if not datas:
            return False

        attachment = attachments.search([
            ('url', '=', REPORT_STYLE_ASSET_URL),
            ('type', '=', 'binary'),
        ], limit=1)

        if attachment:
            try:
                current = attachment.datas
            except Exception:                # noqa: BLE001 — file gone, that is why
                current = None
            if current == datas:
                return False

        outcome = None
        try:
            with env.cr.savepoint():
                if attachment:
                    attachment.write({'datas': datas})
                    outcome = 'rewritten'
                else:
                    attachment = attachments.create({
                        'name': 'res.company.scss',
                        'type': 'binary',
                        'mimetype': 'text/scss',
                        'url': REPORT_STYLE_ASSET_URL,
                        'datas': datas,
                    })
                    self._cb_restore_xmlid(REPORT_STYLE_ASSET_XMLID,
                                           'ir.attachment', attachment.id)
                    outcome = 'recreated'
        except Exception:                    # noqa: BLE001 — one step, not the boot
            _logger.exception(
                "cb_dev_guard: could not rebuild %s; the report stylesheet "
                "stays broken.", REPORT_STYLE_ASSET_URL)
            return False

        _logger.warning(
            "cb_dev_guard: %s was %s from the company settings — without it "
            "web.report_assets_common cannot be compiled and every report, on "
            "screen and in the PDF, shows 'A css error occured'.",
            REPORT_STYLE_ASSET_URL, outcome)

        # The broken bundle is cached as an ir.attachment too: dropping the
        # compiled bundles (Odoo's own API) makes the next page view rebuild
        # them from the repaired stylesheet.
        try:
            attachments.regenerate_assets_bundles()
        except Exception:                    # noqa: BLE001 — rebuilt on demand
            _logger.warning(
                "cb_dev_guard: could not drop the compiled asset bundles; the "
                "repaired stylesheet still applies on the next cache clear.")
        return outcome

    def _cb_restore_xmlid(self, xmlid, model, res_id):
        """Point a (possibly dangling) xml id at ``res_id``, creating it if gone."""
        module, name = xmlid.split('.', 1)
        data = self.env['ir.model.data'].sudo()
        record = data.search([
            ('module', '=', module),
            ('name', '=', name),
            ('model', '=', model),
        ], limit=1)
        if record:
            if record.res_id != res_id:
                record.write({'res_id': res_id})
            return record
        return data.create({
            'module': module,
            'name': name,
            'model': model,
            'res_id': res_id,
            'noupdate': True,
        })

    def _cb_step_members(self, group, tech_ids):
        """``group_tech_admin`` holds the technical administrator, nobody else."""
        if set(group.users.ids) == tech_ids:
            return False
        group.write({'users': [Command.set(sorted(tech_ids))]})
        return sorted(tech_ids)

    def _cb_step_website_groups(self):
        """Move the website-designer implication off the Settings group.

        Only the **strict** policy does that: under ``open`` the Settings
        administrator keeps every permission he ever had, Website included
        (``_cb_step_open_permissions`` puts the implication back).
        """
        if is_open_policy(self.env):
            return False
        env = self.env
        group = env.ref(TECH_ADMIN_GROUP)
        system = env.ref(SYSTEM_GROUP)
        designer = env.ref(WEBSITE_DESIGNER_GROUP, raise_if_not_found=False)
        if not designer:
            return False
        changed = []
        if designer in system.implied_ids:
            system.write({'implied_ids': [Command.unlink(designer.id)]})
            changed.append('removed_from_settings')
        if designer not in group.implied_ids:
            group.write({'implied_ids': [Command.link(designer.id)]})
            changed.append('given_to_tech_admin')
        return changed

    def _cb_step_open_permissions(self):
        """Give back what the strict policy used to take away.

        Switching a database from ``strict`` to ``open`` has to be a real
        change, not a promise: the groups the strict policy stripped (the
        Website designer implication, the Technical Features group) were
        removed from the users, and nothing recorded who had them. The one
        thing that can be restored deterministically is the *implication*
        ::

            base.group_system --implied--> website.group_website_designer

        which ``website`` declares itself, so putting it back is restoring
        stock Odoo rather than guessing. Technical Features stays off on
        purpose: it is the developer/technical interface the module is here
        to hide.
        """
        if not is_open_policy(self.env):
            return False
        env = self.env
        designer = env.ref(WEBSITE_DESIGNER_GROUP, raise_if_not_found=False)
        system = env.ref(SYSTEM_GROUP, raise_if_not_found=False)
        if not designer or not system:
            return False
        if designer in system.implied_ids:
            return False
        system.write({'implied_ids': [Command.link(designer.id)]})
        return 'website designer given back to Settings administrators'

    def _cb_step_admins(self):
        """Tick ``group_limited_admin`` for the optionally configured logins.

        Administrators are normally made from the interface (the box on the
        user form), which is per project and needs no configuration at all.
        This step is only the automated shortcut for a deployment that wants
        the membership guaranteed on every boot; with nothing configured it
        returns immediately. Membership is only ever *added* — an unticked box
        stays unticked.
        """
        env = self.env
        group = env.ref(LIMITED_ADMIN_GROUP, raise_if_not_found=False)
        if not group:
            return False
        wanted = _configured_admin_logins(env)
        if not wanted:
            return False

        users = env['res.users'].sudo().with_context(active_test=False).search(
            expression.OR([[('login', '=ilike', login)] for login in sorted(wanted)]))
        found = {(user.login or '').strip().lower() for user in users}
        unknown = sorted(wanted - found - {TECH_ADMIN_LOGIN})
        if unknown:
            _logger.warning(
                "cb_dev_guard: %s=%s lists unknown login(s): %s — check the "
                "spelling, or create the user first",
                ADMINS_ENV_VAR, ", ".join(sorted(wanted)), ", ".join(unknown))

        targets = users.filtered(
            lambda user: (user.login or '').strip().lower() != TECH_ADMIN_LOGIN)
        newcomers = targets - group.users
        if not newcomers:
            return False
        group.write({'users': [Command.link(user.id) for user in newcomers]})
        _logger.info(
            "cb_dev_guard: Settings granted (limited) to %s",
            ", ".join(sorted(newcomers.mapped('login'))))
        return sorted(newcomers.mapped('login'))

    def _cb_revoked_groups(self):
        """The groups the policy takes away from everybody but the admin."""
        env = self.env
        return env['res.groups'].browse([
            g.id for g in (env.ref(xmlid, raise_if_not_found=False)
                           for xmlid in REVOKED_GROUPS)
            if g
        ])

    def _cb_step_revoked_groups(self, tech_ids):
        """Nobody but the technical administrator keeps a revoked group.

        Strict policy only. Under ``open`` no group is taken away from
        anybody: "open all the permissions" is exactly that, and the parts
        that stay closed are the Apps/Technical menus, developer mode and
        user creation/deletion — none of them a group of a business app.
        """
        if is_open_policy(self.env):
            return False
        env = self.env
        revoked = self._cb_revoked_groups()
        if not revoked:
            return False
        others = env['res.users'].sudo().with_context(
            active_test=False).search([('id', 'not in', list(tech_ids) or [0])])
        offenders = others.filtered(
            lambda user: not _is_system_login(user.login)
            and revoked & user.groups_id)
        if not offenders:
            return False
        detail = {}
        for user in offenders:
            extra = revoked & user.groups_id
            names = _group_names(extra)
            # The login *and* the groups are logged: the summary line only
            # knows the step names, and this is the step that has to explain
            # itself (a template account re-granting a group, for instance).
            _write_then_log(
                user, extra, "cb_dev_guard: revoked %s from %s",
                (", ".join(names), user.login))
            detail[user.login] = names
        return detail

    @api.model
    def cb_strip_revoked_groups(self, users):
        """Clean freshly created users before they can use anything.

        New internal users are copied from ``base.default_user``, and
        ``website`` gives that template its designer group — so without this
        every new administrator would keep the Website app (and the front-end
        editor) until the next restart.
        """
        if is_open_policy(self.env):
            return False
        revoked = self._cb_revoked_groups()
        if not revoked or not users:
            return False
        changed = False
        for user in users.sudo():
            if _is_system_login(user.login) or \
                    (user.login or '').strip().lower() == TECH_ADMIN_LOGIN:
                continue
            extra = revoked & user.groups_id
            if not extra:
                continue
            _write_then_log(
                user, extra, "cb_dev_guard: new user %s created without %s",
                (user.login, ", ".join(_group_names(extra))))
            changed = True
        return changed

    def _cb_step_users_access(self):
        """Settings administrators keep the users list, not create/delete.

        Odoo hides the *New* / *Invite* / *Delete* buttons by itself once the
        access rights refuse the operation. Re-applied here because
        ``-u base`` re-imports its own CSV.
        """
        changed = []
        access = self.env.ref(
            'base.access_res_users_group_erp_manager', raise_if_not_found=False)
        if access and (access.perm_create or access.perm_unlink):
            access.write({'perm_create': False, 'perm_unlink': False})
            changed.append('no create/delete')

        # The record rule's read bit: see the long note in
        # security/cb_dev_guard_security.xml. It has to be *set* here rather
        # than only declared in the XML, because a database that was updated
        # keeps the value it had and the XML alone would not repair it on a
        # database that already ran the older, read-hiding version.
        changed += self._cb_repair_hide_rule()

        return ', '.join(changed)

    def _cb_repair_hide_rule(self):
        """Make the technical-administrator rule hide a *list*, not a read.

        Older databases carry the rule with ``perm_read`` set, which is what
        raised

            Sorry, Mariam doesn't have 'read' access to: User (res.users)

        in list views that draw the user behind a row. A rule is data, so
        shipping a corrected XML does not touch the existing row unless the
        XML's fields are re-applied — which ``-u`` does, but a plain restart
        does not. This step closes that gap at every start.
        """
        rule = self.env.ref(
            'cb_dev_guard.rule_res_users_hide_tech_admin',
            raise_if_not_found=False)
        if not rule or not rule.perm_read:
            return []
        rule.write({'perm_read': False})
        return ['technical administrator readable']

    def _cb_step_menus(self, group):
        """Hide the menus only the technical administrator may see.

        Guarded on purpose: a menu pointed at an **empty** group is a menu
        nobody sees, technical administrator included.
        """
        if not group.users:
            _logger.error(
                "cb_dev_guard: %s is empty — leaving the Apps/Technical/Website "
                "menus visible rather than hiding them from everybody",
                TECH_ADMIN_GROUP)
            return False
        settings = self.env.ref(SETTINGS_MENU, raise_if_not_found=False)
        changed = []
        for xmlid, label in TECH_ADMIN_ONLY_MENUS:
            menu = self.env.ref(xmlid, raise_if_not_found=False)
            if not menu:
                continue        # module not installed in this database
            if settings and settings.parent_id and \
                    settings.parent_id.id == menu.id:
                _logger.error(
                    "cb_dev_guard: not hiding the %s menu — the Settings app is "
                    "nested under it and would disappear for every limited "
                    "administrator", label)
                continue
            if set(menu.groups_id.ids) != {group.id}:
                menu.write({'groups_id': [Command.set([group.id])]})
                changed.append(label)
        return changed

    def _cb_step_expense_admins(self):
        """Give the expense administrators the section, once and for all.

        Why on every boot and not only at install: ``post_init_hook`` runs the
        first time the module is installed and never again, so an upgrade that
        added the group would reach the existing databases *without* anybody in
        it — the customer would upgrade, reopen the screen, and see exactly
        what he saw before. The reconciliation below already runs at every
        start and at every upgrade, which is where a "this must be true"
        invariant belongs.

        Granting only ever adds: an account taken out of the group on purpose
        stays out until somebody ticks it again, because the step does not
        remove anybody.
        """
        from ..hooks import grant_expenses_to_admins
        group = self.env.ref(
            'cb_dev_guard.group_expenses_admin', raise_if_not_found=False)
        if not group:
            return None
        # Import the names here rather than at module level: cb_limited_admin
        # is imported by hooks.py itself, and a top-level import would be a
        # cycle.
        found = grant_expenses_to_admins(self.env)
        if not found:
            return None
        return 'expenses: %s' % ', '.join(
            u.login for u in found if group in u.groups_id)

    def _cb_step_settings_menu(self):
        """Keep the Settings app at the root of the menu tree.

        Odoo only renders a menu when its whole ancestor chain is visible, and
        the policy hides the Apps menu for everybody but the technical
        administrator. A database where ``base.menu_administration`` was
        nested under ``base.menu_management`` (a customization, a migration,
        a theme) therefore lost the Settings app for every limited
        administrator the moment the Apps menu was hidden. Stock Odoo
        declares Settings as a top-level menu; this puts it back there.
        """
        settings = self.env.ref(SETTINGS_MENU, raise_if_not_found=False)
        if not settings or not settings.parent_id:
            return False
        former = settings.parent_id
        settings.write({'parent_id': False})
        _logger.warning(
            "cb_dev_guard: the Settings app was nested under %r; moved it back "
            "to the top level. A menu nested under the Apps menu disappears "
            "for everybody who cannot see the Apps menu.",
            former.complete_name)
        return 'moved to the root (was under %s)' % former.complete_name

    def _cb_verify_settings_visible(self, tech_ids):
        """Last line of defence: can a Settings administrator still see it?

        Checked with Odoo's own visibility computation, on a real Settings
        administrator (not the technical one). If the Settings app is not in
        the resulting menu tree, the log names the ancestor responsible, so
        the next report is a diagnosis instead of a guess.
        """
        env = self.env
        settings = env.ref(SETTINGS_MENU, raise_if_not_found=False)
        system = env.ref(SYSTEM_GROUP, raise_if_not_found=False)
        if not settings or not system:
            return False
        sample = env['res.users'].sudo().with_context(active_test=False).search(
            [('groups_id', 'in', system.ids),
             ('id', 'not in', sorted(tech_ids) or [0])], limit=1)
        if not sample:
            return False
        visible = env['ir.ui.menu'].with_user(sample)._visible_menu_ids()
        if settings.id in visible:
            return False
        # Name the ancestor whose groups exclude the sample user: that is the
        # record to look at, and the policy never writes it.
        culprit, node = settings, settings
        while node:
            if node.groups_id and not (node.groups_id & sample.groups_id):
                culprit = node
            node = node.parent_id
        _logger.error(
            "cb_dev_guard: %r cannot see the Settings app any more. The menu "
            "blocking it is %r (groups: %s) — check its parent chain. The "
            "limited-administrator policy does not write that record.",
            sample.login, culprit.complete_name,
            ", ".join(culprit.groups_id.mapped('name')) or "none")
        return False

    # ------------------------------------------------------------------
    # Undo
    # ------------------------------------------------------------------
    @api.model
    def cb_restore(self):
        """Give ``base`` and ``website`` their records back (idempotent).

        Used by both kill switches, and shared with the uninstall hook. The
        revoked groups are not handed back: the policy does not record who
        had them, and re-granting access on its own would be worse than
        asking.
        """
        changes = restore_original_records(self.env.sudo())
        if changes:
            self.env.registry.clear_cache()
        return changes

    # ------------------------------------------------------------------
    @api.model
    def cb_describe(self):
        """Small diagnostic used by the deploy scripts and the tests."""
        env = self.env
        group = env.ref(TECH_ADMIN_GROUP, raise_if_not_found=False)
        system = env.ref(SYSTEM_GROUP, raise_if_not_found=False)
        designer = env.ref(WEBSITE_DESIGNER_GROUP, raise_if_not_found=False)
        return {
            'tech_admin_login': TECH_ADMIN_LOGIN,
            'switched_off_by': _policy_switched_off(env) or False,
            'group': group.id if group else False,
            'members': sorted(group.users.mapped('login')) if group else [],
            'admin_group': env.ref(LIMITED_ADMIN_GROUP, raise_if_not_found=False).id
                if env.ref(LIMITED_ADMIN_GROUP, raise_if_not_found=False) else False,
            'admins_from_configuration': sorted(_configured_admin_logins(env)),
            'settings_menu_parent': env.ref(SETTINGS_MENU).parent_id.complete_name
                if env.ref(SETTINGS_MENU, raise_if_not_found=False) else False,
            'settings_implies_designer': bool(
                designer and system and designer in system.implied_ids),
            'menus': {
                label: sorted(env.ref(xmlid).groups_id.mapped('name'))
                for xmlid, label in TECH_ADMIN_ONLY_MENUS
                if env.ref(xmlid, raise_if_not_found=False)
            },
        }
