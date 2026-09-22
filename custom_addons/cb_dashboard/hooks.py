# -*- coding: utf-8 -*-
"""Make the dashboard the landing page, reversibly.

Odoo's ``res.users.action_id`` ("Home Action") is the supported way to
choose what a user sees after login, so that is what is set here rather
than patching a controller. Two consequences that matter:

* the change is visible and editable by the user in their own preferences —
  nothing is hidden or forced;
* uninstalling cleanly reverts it, because ``uninstall_hook`` clears exactly
  the users that were pointed at this action and leaves everyone else alone.
"""

import logging

_logger = logging.getLogger(__name__)

_ACTION_XMLID = "cb_dashboard.action_cb_dashboard"


def post_init_hook(env):
    """Point every internal user (and the template for future ones) here."""
    action = env.ref(_ACTION_XMLID, raise_if_not_found=False)
    if not action:
        _logger.warning("CareerBook dashboard action not found; skipping.")
        return

    # `action_id` targets ir.actions.actions — the base table every action
    # type shares — so the client action's own id is the right value.
    users = env["res.users"].sudo().search([
        ("share", "=", False),          # internal users only, never portal
        ("active", "in", (True, False)),
    ])
    # Respect anyone who already chose a home action of their own.
    users.filtered(lambda u: not u.action_id).write({"action_id": action.id})

    template = env.ref("base.default_user", raise_if_not_found=False)
    if template and not template.action_id:
        template.sudo().write({"action_id": action.id})

    _logger.info("CareerBook dashboard set as home for %s user(s)", len(users))


def uninstall_hook(env):
    """Release only the users we pointed at the dashboard."""
    action = env.ref(_ACTION_XMLID, raise_if_not_found=False)
    if not action:
        return
    users = env["res.users"].sudo().with_context(active_test=False).search([
        ("action_id", "=", action.id),
    ])
    users.write({"action_id": False})
