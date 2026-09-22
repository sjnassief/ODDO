# -*- coding: utf-8 -*-
"""App management gate.

Every UI path that installs / uninstalls / upgrades a module ends on one
of the ``button_*`` methods of ``ir.module.module`` — the Apps kanban
buttons, the uninstall confirm dialog and the Settings module toggles
(res.config.settings execute → button_immediate_install) alike.

CLI runs (``odoo-bin -i / -u``, used by the deploy entrypoint) carry no
HTTP request and pass through untouched, so platform deploys keep working;
registry-time auto-install sweeps run without a request as well.
"""

import functools

from odoo import models
from odoo.exceptions import AccessError
from odoo.http import request

LOCKED_MESSAGE = (
    "CareerBook developer gate\n"
    "Installing, removing or updating apps is locked. Unlock it with the "
    "lock icon in the top bar (the developer password is the database "
    "password), then try again.\n\n"
    "بوابة المطور\n"
    "تثبيت وإزالة وتحديث التطبيقات مقفول. افتح القفل من أيقونة القفل في "
    "الشريط العلوي بكلمة سر قاعدة البيانات ثم أعد المحاولة."
)


def _gated(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        if request and not self.env['ir.http']._cb_dev_unlocked():
            raise AccessError(LOCKED_MESSAGE)
        return method(self, *args, **kwargs)
    return wrapper


class IrModuleModule(models.Model):
    _inherit = 'ir.module.module'

    @_gated
    def button_immediate_install(self):
        return super().button_immediate_install()

    @_gated
    def button_immediate_uninstall(self):
        return super().button_immediate_uninstall()

    @_gated
    def button_immediate_upgrade(self):
        return super().button_immediate_upgrade()

    @_gated
    def button_install(self):
        return super().button_install()

    @_gated
    def button_uninstall(self):
        return super().button_uninstall()

    @_gated
    def button_upgrade(self):
        return super().button_upgrade()

    @_gated
    def button_install_cancel(self):
        return super().button_install_cancel()

    @_gated
    def button_uninstall_cancel(self):
        return super().button_uninstall_cancel()

    @_gated
    def button_upgrade_cancel(self):
        return super().button_upgrade_cancel()
