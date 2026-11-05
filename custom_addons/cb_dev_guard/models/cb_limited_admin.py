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
  (``models/res_users.py``),
* no Website app, no website settings, no front-end editor.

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

Nothing here deletes data: group membership and menu visibility are
reconciled, not destroyed. Putting a user back into a revoked group by hand
works until the next boot; give them ``group_tech_admin`` instead if they
really need the power.
"""

import logging

from odoo import Command, api, models

from .cb_tech_admin import TECH_ADMIN_LOGIN, tech_admin_ids

_logger = logging.getLogger(__name__)

TECH_ADMIN_GROUP = 'cb_dev_guard.group_tech_admin'
SYSTEM_GROUP = 'base.group_system'

#: The group ``website`` implies on ``base.group_system``; moved to us.
WEBSITE_DESIGNER_GROUP = 'website.group_website_designer'

#: Groups taken away from every user but the technical administrator.
REVOKED_GROUPS = (
    'base.group_no_one',                        # Technical menus
    'website.group_website_designer',           # Website app, settings, editor
    'website.group_website_restricted_editor',  # front-end editor
)

#: Menus that must only be reachable by the technical administrator.
TECH_ADMIN_ONLY_MENUS = (
    ('base.menu_management', 'Apps'),
    ('base.menu_custom', 'Technical'),
    ('website.menu_website_configuration', 'Website'),
)


class CbLimitedAdmin(models.AbstractModel):
    _name = 'cb.limited.admin'
    _description = 'Limited administrator policy'

    # ------------------------------------------------------------------
    # Two entry points: the data file (<function>) for every module
    # install/update, and _register_hook for every server start — the second
    # is what repairs the damage done by a later `-u website`.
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
    def cb_apply(self):
        """Make the database match the policy. Idempotent, cheap when clean.

        Returns a dict describing what was changed (empty when the database
        was already correct), which is what the tests assert on.
        """
        env = self.env
        group = env.ref(TECH_ADMIN_GROUP, raise_if_not_found=False)
        system = env.ref(SYSTEM_GROUP, raise_if_not_found=False)
        if not group or not system:
            # Module not fully loaded yet (or base half-installed).
            return {}

        changes = {}
        tech_ids = set(tech_admin_ids(env))

        # 1. the group holds the technical administrator and nobody else
        if tech_ids and set(group.users.ids) != tech_ids:
            group.write({'users': [Command.set(sorted(tech_ids))]})
            changes['members'] = sorted(tech_ids)

        # 2. the website designer implication moves from Settings to us
        designer = env.ref(WEBSITE_DESIGNER_GROUP, raise_if_not_found=False)
        if designer:
            if designer in system.implied_ids:
                system.write({'implied_ids': [Command.unlink(designer.id)]})
                changes['designer_implied_by_settings'] = False
            if designer not in group.implied_ids:
                group.write({'implied_ids': [Command.link(designer.id)]})
                changes['designer_implied_by_tech_admin'] = True

        # 3. nobody else keeps a revoked group
        revoked = env['res.groups'].browse([
            g.id for g in (env.ref(xmlid, raise_if_not_found=False)
                           for xmlid in REVOKED_GROUPS)
            if g
        ])
        if revoked:
            others = env['res.users'].sudo().with_context(
                active_test=False).search([('id', 'not in', list(tech_ids) or [0])])
            offenders = others.filtered(lambda user: revoked & user.groups_id)
            if offenders:
                for user in offenders:
                    user.write({'groups_id': [
                        Command.unlink(g.id) for g in revoked & user.groups_id
                    ]})
                changes['groups_revoked_from'] = offenders.mapped('login')

        # 4. Settings administrators keep the users list, not the create and
        # delete bits (Odoo hides the "New"/"Invite"/"Delete" buttons once
        # the access rights refuse the operation). Re-applied here because
        # `-u base` re-imports its own CSV.
        access = env.ref(
            'base.access_res_users_group_erp_manager', raise_if_not_found=False)
        if access and (access.perm_create or access.perm_unlink):
            access.write({'perm_create': False, 'perm_unlink': False})
            changes['res_users_create'] = 'technical administrator only'

        # 5. the menus only the technical administrator may see
        for xmlid, label in TECH_ADMIN_ONLY_MENUS:
            menu = env.ref(xmlid, raise_if_not_found=False)
            if not menu:
                continue        # module not installed in this database
            if set(menu.groups_id.ids) != {group.id}:
                menu.write({'groups_id': [Command.set([group.id])]})
                changes.setdefault('menus', []).append(label)

        if changes:
            # load_menus() and has_group() are ormcached per user: without
            # this the old visibility survives until the next restart.
            env.registry.clear_cache()
            _logger.info(
                "cb_dev_guard: limited-administrator policy applied: %s",
                ", ".join(sorted(changes)))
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
            'group': group.id if group else False,
            'members': sorted(group.users.mapped('login')) if group else [],
            'settings_implies_designer': bool(
                designer and system and designer in system.implied_ids),
            'menus': {
                label: sorted(env.ref(xmlid).groups_id.mapped('name'))
                for xmlid, label in TECH_ADMIN_ONLY_MENUS
                if env.ref(xmlid, raise_if_not_found=False)
            },
        }
