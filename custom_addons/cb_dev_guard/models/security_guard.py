# -*- coding: utf-8 -*-
"""Keep the security configuration in the technical administrator's hands.

The account is hidden by a record rule and the gate is bound to one login,
so the only way for another administrator to undo that is to edit the
security configuration itself — deleting the hiding rule, widening the
access rights, … These overrides close that path: record rules and access
rights can only be written by the technical administrator from the web
interface.

Command-line runs (``odoo-bin -i / -u`` in the deploy entrypoint, module
data loading, registry init) have no HTTP request and are never blocked, so
the normal upgrade path keeps working.
"""

from odoo import api, models
from odoo.exceptions import AccessError
from odoo.http import request

from .cb_tech_admin import TECH_ADMIN_ONLY


def _cb_security_write_allowed(env):
    """Whether the current context may rewrite the security configuration."""
    if not request:
        # CLI, cron, module data loading, registry init: not a user action.
        return True
    if env.su:
        return True
    return env['res.users']._cb_is_tech_admin()


class IrRule(models.Model):
    _inherit = 'ir.rule'

    @api.model_create_multi
    def create(self, vals_list):
        if not _cb_security_write_allowed(self.env):
            raise AccessError(TECH_ADMIN_ONLY)
        return super().create(vals_list)

    def write(self, vals):
        if not _cb_security_write_allowed(self.env):
            raise AccessError(TECH_ADMIN_ONLY)
        return super().write(vals)

    def unlink(self):
        if not _cb_security_write_allowed(self.env):
            raise AccessError(TECH_ADMIN_ONLY)
        return super().unlink()


class IrModelAccess(models.Model):
    _inherit = 'ir.model.access'

    @api.model_create_multi
    def create(self, vals_list):
        if not _cb_security_write_allowed(self.env):
            raise AccessError(TECH_ADMIN_ONLY)
        return super().create(vals_list)

    def write(self, vals):
        if not _cb_security_write_allowed(self.env):
            raise AccessError(TECH_ADMIN_ONLY)
        return super().write(vals)

    def unlink(self):
        if not _cb_security_write_allowed(self.env):
            raise AccessError(TECH_ADMIN_ONLY)
        return super().unlink()
