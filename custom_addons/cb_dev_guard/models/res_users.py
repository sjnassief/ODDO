# -*- coding: utf-8 -*-
"""Protections around the technical administrator account itself.

The account is hidden from everybody else by a record rule (see
``security/cb_dev_guard_security.xml``), but a record rule is only the
first line of defence: ``sudo`` and superuser code ignore it, and an
administrator who guessed the id could still try to write to the record
directly. These overrides therefore refuse, for every non-technical
administrator:

* any write on that record (password reset, e-mail change, …);
* its deletion;
* any change of its ``login`` and any archiving — even when the technical
  administrator himself asks for it, because the login *is* the identity
  used by the developer gate: renaming it would lock the gate forever.
"""

import logging

from odoo import api, models
from odoo.exceptions import AccessError

from .cb_tech_admin import (
    LIMITED_ADMIN_ONLY,
    TECH_ADMIN_LOGIN,
    TECH_ADMIN_ONLY,
    is_limited_admin,
    is_tech_admin,
    tech_admin_ids,
)

_logger = logging.getLogger(__name__)

LOGIN_LOCKED = (
    "CareerBook security\n"
    "The login of the technical administrator cannot be changed from the "
    "interface: it is the identity that unlocks developer mode. Change it "
    "with a direct SQL update on res_users if you really need to.\n\n"
    "أمان CareerBook\n"
    "لا يمكن تغيير اسم دخول المسؤول التقني من الواجهة لأنه هوية فتح وضع "
    "المطور. غيّره بتحديث SQL مباشر على جدول res_users إذا لزم الأمر."
)

ARCHIVE_LOCKED = (
    "CareerBook security\n"
    "The technical administrator cannot be archived: nobody would be able to "
    "unlock developer mode or manage apps again.\n\n"
    "أمان CareerBook\n"
    "لا يمكن أرشفة حساب المسؤول التقني، لأن أحدًا لن يستطيع فتح وضع المطور "
    "أو إدارة التطبيقات بعد ذلك."
)

# Fields a limited administrator may not write on *any* user: they are the
# switches that hand out power or take an account over. Everything else (name,
# language, timezone, signature, photo, …) stays editable, which is what the
# users list is for.
PROTECTED_FIELDS = (
    'groups_id',        # privilege escalation
    'login',            # could shadow the technical administrator's identity
    'password',         # account takeover (own password stays allowed)
    'active',           # archiving users
    'share',            # turning an internal user into a portal user
    'company_id',       # access to another company's data
    'company_ids',
    'action_id',        # default action, only relevant with Technical rights
)

DELETE_LOCKED = (
    "CareerBook security\n"
    "The technical administrator account cannot be deleted.\n\n"
    "أمان CareerBook\n"
    "لا يمكن حذف حساب المسؤول التقني."
)


class ResUsers(models.Model):
    _inherit = 'res.users'

    # ------------------------------------------------------------------
    # Helpers shared with the other models of this module
    # ------------------------------------------------------------------
    @api.model
    def _cb_is_tech_admin(self):
        return is_tech_admin(self.env)

    @api.model
    def _cb_is_limited_admin(self):
        return is_limited_admin(self.env)

    @api.model
    def _cb_tech_admin_ids(self):
        return tech_admin_ids(self.env)

    def _cb_tech_admin_records(self):
        tech_ids = set(self._cb_tech_admin_ids())
        return self.browse([rid for rid in self.ids if rid in tech_ids])

    # ------------------------------------------------------------------
    # User creation: limited administrators cannot create accounts
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        # The access rights already refuse it (``ir.model.access`` gives
        # ``create`` to the technical administrator only), but the message is
        # much clearer than a bare AccessError, and the check also covers a
        # database where the access row was reverted by hand.
        if is_limited_admin(self.env):
            raise AccessError(LIMITED_ADMIN_ONLY)
        users = super().create(vals_list)
        # New internal users are copied from ``base.default_user``, which
        # ``website`` turns into a website designer: clean them before they
        # can open the Website app or the front-end editor.
        if 'cb.limited.admin' not in self.env:
            # Our module is not loaded yet (base/demo data being installed).
            return users
        try:
            self.env['cb.limited.admin'].sudo().cb_strip_revoked_groups(users)
        except Exception:
            # Never let housekeeping make user creation fail.
            _logger.exception(
                "cb_dev_guard: could not clean the groups of the new user(s)")
        return users

    # ------------------------------------------------------------------
    # Write / delete protection
    # ------------------------------------------------------------------
    def write(self, vals):
        if not self.env.su:
            if is_limited_admin(self.env):
                self._cb_check_limited_write(vals)
            tech = self._cb_tech_admin_records()
            if tech:
                if not self._cb_is_tech_admin():
                    raise AccessError(TECH_ADMIN_ONLY)
                new_login = vals.get('login')
                if (new_login is not None
                        and (new_login or '').strip().lower()
                        != TECH_ADMIN_LOGIN):
                    raise AccessError(LOGIN_LOCKED)
                if 'active' in vals and not vals['active']:
                    raise AccessError(ARCHIVE_LOCKED)
        return super().write(vals)

    def _cb_check_limited_write(self, vals):
        """Refuse the fields a limited administrator must not touch."""
        blocked = sorted(set(vals) & set(PROTECTED_FIELDS))
        if not blocked:
            return
        # Changing one's own password is a normal, harmless operation
        # (Preferences > Change Password) and never touches anybody else.
        if blocked == ['password'] and set(self.ids) <= {self.env.uid}:
            return
        raise AccessError(LIMITED_ADMIN_ONLY)

    def unlink(self):
        if not self.env.su and self._cb_tech_admin_records():
            raise AccessError(DELETE_LOCKED)
        return super().unlink()
