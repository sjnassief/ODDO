# -*- coding: utf-8 -*-
"""App management gate.

Every UI path that installs / uninstalls / upgrades a module ends on one
of the ``button_*`` methods of ``ir.module.module`` — the Apps kanban
buttons, the uninstall confirm dialog and the Settings module toggles
(res.config.settings execute → button_immediate_install) alike.

CLI runs (``odoo-bin -i / -u``, used by the deploy entrypoint) carry no
HTTP request and pass through untouched, so platform deploys keep working;
registry-time auto-install sweeps run without a request as well.

Under the default **open** access policy (``cb_tech_admin.access_policy``),
a Settings administrator may install and upgrade — every Settings tab ends on
one of those calls, so refusing them made "Apply" answer "Access Error:
CareerBook developer gate". Removing an app stays gated, and the Apps menu
stays hidden for everybody but the technical administrator.
"""

import functools

from odoo import models
from odoo.exceptions import AccessError
from odoo.http import request

from .cb_tech_admin import (
    TECH_ADMIN_LOCKED,
    is_open_policy,
    is_settings_admin,
)

LOCKED_MESSAGE = (
    "CareerBook developer gate\n"
    "Installing, removing or updating apps is locked. Only the technical "
    "administrator can unlock it, with the lock icon in the top bar (the "
    "developer password is the database password).\n\n"
    "بوابة المطور\n"
    "تثبيت وإزالة وتحديث التطبيقات مقفول، ولا يفتحه إلا المسؤول التقني من "
    "أيقونة القفل في الشريط العلوي بكلمة سر قاعدة البيانات."
)


def _settings_administrator_may_proceed(env):
    """Whether the *open* access policy lets this Settings administrator in.

    ``open`` is the default policy (see ``cb_tech_admin.access_policy``): the
    Settings page is the administrator's workspace, and **every** tab of it can
    end on a module operation — enabling an option installs the module that
    carries it. Refusing those turned "Apply" into::

        Access Error: CareerBook developer gate — Developer mode and app
        management are locked, and only the technical administrator can
        unlock them.

    on a plain Sales settings save. Installing and upgrading are therefore
    allowed for Settings administrators in ``open`` mode; **removing** an app
    stays in the technical administrator's hands, and the Apps menu stays
    hidden for everybody else either way (see ``cb_limited_admin``).
    """
    if not is_open_policy(env):
        return False
    return is_settings_admin(env)


def _gated(allow_settings_admin=False):
    """Refuse the call for everybody but the (unlocked) technical administrator.

    ``allow_settings_admin=True`` marks the operations a Settings page needs;
    those pass in ``open`` mode, and the destructive ones (uninstall) do not.
    """
    def decorator(method):
        @functools.wraps(method)
        def wrapper(self, *args, **kwargs):
            if request:
                # Registry updates use a separate cursor while the HTTP request
                # stays open. Reading request.env.user here can wait on locks
                # held by that very update, leaving both cursors stuck. Check
                # the actual request user on the cursor performing the module
                # operation.
                actor_env = self.env(user=request.env.uid, su=False)
                unlocked = actor_env['ir.http']._cb_dev_unlocked(actor_env)
                if not unlocked:
                    if allow_settings_admin and \
                            _settings_administrator_may_proceed(actor_env):
                        return method(self, *args, **kwargs)
                    # Distinguish an unauthorized user from a locked tech admin.
                    if not actor_env['res.users']._cb_is_tech_admin():
                        raise AccessError(TECH_ADMIN_LOCKED)
                    raise AccessError(LOCKED_MESSAGE)
            return method(self, *args, **kwargs)
        return wrapper
    return decorator


class IrModuleModule(models.Model):
    _inherit = 'ir.module.module'

    @_gated(allow_settings_admin=True)
    def button_immediate_install(self):
        return super().button_immediate_install()

    @_gated
    def button_immediate_uninstall(self):
        return super().button_immediate_uninstall()

    @_gated(allow_settings_admin=True)
    def button_immediate_upgrade(self):
        return super().button_immediate_upgrade()

    @_gated(allow_settings_admin=True)
    def button_install(self):
        return super().button_install()

    @_gated
    def button_uninstall(self):
        return super().button_uninstall()

    @_gated(allow_settings_admin=True)
    def button_upgrade(self):
        return super().button_upgrade()

    @_gated(allow_settings_admin=True)
    def write(self, vals):
        # Module state also changes through plain writes (RPC, import files,
        # the Settings toggles of some modules), so the buttons alone are not
        # enough: the record itself is now locked.
        return super().write(vals)

    @_gated(allow_settings_admin=True)
    def button_install_cancel(self):
        return super().button_install_cancel()

    @_gated(allow_settings_admin=True)
    def button_uninstall_cancel(self):
        return super().button_uninstall_cancel()

    @_gated(allow_settings_admin=True)
    def button_upgrade_cancel(self):
        return super().button_upgrade_cancel()
