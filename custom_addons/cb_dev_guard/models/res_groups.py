# -*- coding: utf-8 -*-
"""Keep the *groups* out of a limited administrator's reach.

Odoo grants full create/write/unlink on ``res.groups`` to
``base.group_erp_manager`` (``access_res_groups_group_erp_manager``), and a
limited administrator is an ``erp_manager``: without this file the whole
policy is one RPC call away from being undone —

    res.groups.write([<the technical administrator's group>], {'users': [(4, me)]})

— which would give back the Apps menu, the Technical menus and app management
until the next server start.

The overrides below therefore refuse, for a limited administrator acting from
the web interface:

* creating a group (the usual way around the check below: create a group that
  implies the technical one, then put yourself in it),
* deleting a group,
* writing ``implied_ids`` on any group,
* writing ``users`` on a group that hands out power (the technical
  administrator's group, the "CareerBook Administrator" group, Settings, and
  Access Rights).

Renaming a group or editing its comment still works, and so do the Settings
toggles a limited administrator is supposed to use: those write ``users`` on
business groups (multi-currency, multi-UoM, …), never on these four.

Under the default **open** access policy nothing here applies: the
administrator manages groups like any Settings administrator, and this file
only restores the strict behaviour (`cb_dev_guard.access_policy = strict`).

Command-line runs (``odoo-bin -i / -u``, module data loading, ``sudo``) are
never blocked: the policy itself writes to these groups at every boot.
"""

from odoo import models
from odoo.exceptions import AccessError

from .cb_tech_admin import LIMITED_ADMIN_ONLY, is_restricted_admin

#: Groups whose membership is a privilege switch of its own.
PROTECTED_GROUPS = (
    'cb_dev_guard.group_tech_admin',
    'cb_dev_guard.group_limited_admin',
    'base.group_system',
    'base.group_erp_manager',
)


class ResGroups(models.Model):
    _inherit = 'res.groups'

    def _cb_protected_groups(self):
        groups = self.env['res.groups']
        for xmlid in PROTECTED_GROUPS:
            groups |= self.env.ref(xmlid, raise_if_not_found=False)
        return groups

    def write(self, vals):
        if is_restricted_admin(self.env):
            if 'implied_ids' in vals:
                raise AccessError(LIMITED_ADMIN_ONLY)
            if 'users' in vals and (self & self._cb_protected_groups()):
                raise AccessError(LIMITED_ADMIN_ONLY)
        return super().write(vals)

    def unlink(self):
        if is_restricted_admin(self.env):
            raise AccessError(LIMITED_ADMIN_ONLY)
        return super().unlink()

    def create(self, vals_list):
        # A new group is only useful for a limited administrator as a bridge
        # to a group he may not touch directly, so creating one is refused.
        if is_restricted_admin(self.env):
            raise AccessError(LIMITED_ADMIN_ONLY)
        return super().create(vals_list)
