# -*- coding: utf-8 -*-
"""Give back the records this module borrowed from other modules.

The module borrows four things that belong to ``base`` and ``website``:
the groups of the Apps menu, the groups of the Technical menu, the
``create``/``unlink`` bits of the Settings access row on ``res.users`` and the
``groups`` of the Website app menu. They are declared as overrides of *their*
records, so removing this module would otherwise leave them pointing at a
group that no longer exists — and a menu without groups is a menu for
everybody.

``uninstall_hook`` runs just before Odoo drops this module's records (see
``odoo/modules/loading.py``, STEP 5), which is exactly when the values have to
be put back.
"""

import logging

from odoo import Command

_logger = logging.getLogger(__name__)


def uninstall_hook(env):
    system = env.ref('base.group_system', raise_if_not_found=False)
    if not system:
        _logger.warning(
            "cb_dev_guard: base.group_system not found while uninstalling, "
            "menu groups left untouched")
        return

    # Apps menu: back to the Settings group, as declared by `base`.
    apps = env.ref('base.menu_management', raise_if_not_found=False)
    if apps:
        apps.write({'groups_id': [Command.set([system.id])]})

    # Technical menu: back to Technical Features.
    technical = env.ref('base.menu_custom', raise_if_not_found=False)
    no_one = env.ref('base.group_no_one', raise_if_not_found=False)
    if technical and no_one:
        technical.write({'groups_id': [Command.set([no_one.id])]})

    # Settings administrators manage users again once the gate is gone.
    access = env.ref(
        'base.access_res_users_group_erp_manager', raise_if_not_found=False)
    if access:
        access.write({'perm_create': True, 'perm_unlink': True})

    # Website app menu: `website` declares it for every internal user.
    website_menu = env.ref(
        'website.menu_website_configuration', raise_if_not_found=False)
    user_group = env.ref('base.group_user', raise_if_not_found=False)
    if website_menu and user_group:
        website_menu.write({'groups_id': [Command.set([user_group.id])]})

    # The website designer implication goes back to the Settings group.
    designer = env.ref(
        'website.group_website_designer', raise_if_not_found=False)
    if designer and designer not in system.implied_ids:
        system.write({'implied_ids': [Command.link(designer.id)]})

    _logger.info(
        "cb_dev_guard: restored the menu groups and the res.users access bits "
        "borrowed from base/website")
