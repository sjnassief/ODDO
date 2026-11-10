# -*- coding: utf-8 -*-
"""Give back the records this module borrowed from other modules.

The module borrows four things that belong to ``base`` and ``website``:
the groups of the Apps menu, the groups of the Technical menu, the
``create``/``unlink`` bits of the Settings access row on ``res.users`` and the
``groups`` of the Website app menu. They are declared as overrides of *their*
records, so removing this module would otherwise leave them pointing at a
group that no longer exists — and a menu without groups is a menu for
everybody.

``restore_original_records`` is the single implementation, used by

* ``uninstall_hook`` — runs just before Odoo drops this module's records (see
  ``odoo/modules/loading.py``, STEP 5), which is exactly when the values have
  to be put back;
* ``cb.limited.admin.cb_restore`` — the two kill switches of the policy
  (``ODOO_CB_LIMITED_ADMIN=0`` in the environment, or the system parameter
  ``cb_dev_guard.limited_admin=0``), so the database can be brought back to
  its stock behaviour without the web interface.
"""

import logging

from odoo import Command

_logger = logging.getLogger(__name__)


def restore_original_records(env):
    """Put ``base``/``website`` menu groups and access rights back.

    Idempotent: returns a dict of what actually changed, empty when the
    records were already stock Odoo. Never raises for a missing record — the
    module has to survive databases where ``website`` is not installed.
    """
    system = env.ref('base.group_system', raise_if_not_found=False)
    if not system:
        _logger.warning(
            "cb_dev_guard: base.group_system not found, menu groups left "
            "untouched")
        return {}

    changes = {}

    # Apps menu: back to the Settings group, as declared by `base`.
    apps = env.ref('base.menu_management', raise_if_not_found=False)
    if apps and set(apps.groups_id.ids) != {system.id}:
        apps.write({'groups_id': [Command.set([system.id])]})
        changes['apps_menu'] = 'Settings group'

    # Technical menu: back to Technical Features.
    technical = env.ref('base.menu_custom', raise_if_not_found=False)
    no_one = env.ref('base.group_no_one', raise_if_not_found=False)
    if technical and no_one and set(technical.groups_id.ids) != {no_one.id}:
        technical.write({'groups_id': [Command.set([no_one.id])]})
        changes['technical_menu'] = 'Technical Features group'

    # Settings administrators manage users again once the gate is gone.
    access = env.ref(
        'base.access_res_users_group_erp_manager', raise_if_not_found=False)
    if access and not (access.perm_create and access.perm_unlink):
        access.write({'perm_create': True, 'perm_unlink': True})
        changes['res_users_access'] = 'create and unlink restored'

    # Website app menu: `website` declares it for every internal user.
    website_menu = env.ref(
        'website.menu_website_configuration', raise_if_not_found=False)
    user_group = env.ref('base.group_user', raise_if_not_found=False)
    if website_menu and user_group and (
            set(website_menu.groups_id.ids) != {user_group.id}):
        website_menu.write({'groups_id': [Command.set([user_group.id])]})
        changes['website_menu'] = 'every internal user'

    # The website designer implication goes back to the Settings group.
    designer = env.ref(
        'website.group_website_designer', raise_if_not_found=False)
    if designer and designer not in system.implied_ids:
        system.write({'implied_ids': [Command.link(designer.id)]})
        changes['website_designer'] = 'implied by the Settings group again'

    if changes:
        _logger.info(
            "cb_dev_guard: restored the records borrowed from base/website: %s",
            ", ".join(sorted(changes)))
    return changes


def uninstall_hook(env):
    """Restore everything before Odoo removes this module's records."""
    restore_original_records(env)


#: Logins or names that run the expense cycle on the projects this module was
#: written for. Matched case-insensitively, on a substring, against both the
#: login and the name — `mariam`, `Mariam Hassan` and `mariam@alrgaa.com` all
#: hit, and `Efraim Girges` hits `efraim`.
EXPENSE_ADMIN_CANDIDATES = ('mariam', 'mariem', 'efraim', 'ephraim')

#: Set to ``1`` to give the expense section to **every** Settings administrator
#: instead of the named accounts. A deployment decision, so it is a parameter
#: and not a field: ``cb_dev_guard.expenses_every_admin``.
EXPENSE_EVERY_ADMIN_PARAM = 'cb_dev_guard.expenses_every_admin'


def grant_expenses_to_admins(env):
    """Put the known administrators in the *Expenses for Administrators* group.

    Why a hook and not XML: the logins are the customer's, not the module's.
    A ``<record>`` with a hard-coded login would create an account with an
    unusable password on a database where the name is spelled differently, and
    the group has to be *granted*, not created.

    Why not every Settings user: the group carries
    ``hr_expense.group_hr_expense_manager``, i.e. approving and posting every
    expense report in the company. That is a job, and an administrator hired
    for the accounts must not silently acquire it — so this hook only touches
    the accounts it was asked for, and the log says exactly which ones, or
    what to do when none of them exists.

    A group that is already in place is left alone: the account may have been
    removed from it on purpose.
    """
    group = env.ref(
        'cb_dev_guard.group_expenses_admin', raise_if_not_found=False)
    if not group:
        return env['res.users']

    Users = env['res.users'].with_context(active_test=False)
    found = Users.browse()

    # ``every_admin``: the answer to "open it for Mariam, Efraim, or any
    # administrator". A system parameter rather than a field because it is a
    # deployment decision — one database wants the section for its two named
    # administrators, the next wants it for whoever holds Settings.
    if env['ir.config_parameter'].sudo().get_param(EXPENSE_EVERY_ADMIN_PARAM) \
            in ('1', 'true', 'True', 'yes'):
        settings = env.ref('base.group_system', raise_if_not_found=False)
        if settings:
            everyone = Users.search([('groups_id', 'in', settings.id)])
            missing = everyone - everyone.filtered(lambda u: group in u.groups_id)
            if missing:
                missing.write({'groups_id': [Command.link(group.id)]})
            _logger.info(
                "cb_dev_guard: \"Expenses for Administrators\" granted to every "
                "Settings administrator (%s)", ', '.join(everyone.mapped('login')))
            return everyone

    for candidate in EXPENSE_ADMIN_CANDIDATES:
        domain = ['|', ('login', '=ilike', candidate), ('name', '=ilike', candidate)]
        user = Users.search(domain, limit=1)
        if not user:
            domain = ['|', ('login', 'ilike', candidate), ('name', 'ilike', candidate)]
            user = Users.search(domain, limit=1)
        if user:
            found |= user

    if not found:
        _logger.info(
            "cb_dev_guard: no account found for %s. To give an administrator "
            "the expense section, tick \"Expenses for Administrators\" on the "
            "user form (Settings > Users > Access Rights > Administration).",
            ', '.join(EXPENSE_ADMIN_CANDIDATES))
        return found

    missing = found - found.filtered(lambda u: group in u.groups_id)
    if missing:
        missing.write({'groups_id': [Command.link(group.id)]})
    _logger.info(
        "cb_dev_guard: \"Expenses for Administrators\" %s to %s",
        'granted' if missing else 'already held',
        ', '.join('%s (%s)' % (u.name, u.login) for u in found))
    return found


def post_init_hook(env):
    """Install/upgrade: grant the expense group, do not fail the install."""
    try:
        grant_expenses_to_admins(env)
    except Exception:                      # pragma: no cover - defensive
        _logger.exception(
            "cb_dev_guard: could not grant \"Expenses for Administrators\"; "
            "tick it by hand in Settings > Users.")
