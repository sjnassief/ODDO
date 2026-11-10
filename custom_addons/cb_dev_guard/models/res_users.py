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

What a limited administrator *may* do (17.0.1.6.0)
---------------------------------------------------
Everything on the other accounts except creating, deleting and archiving
them: name, e-mail, login, password, language, timezone, company, signature.
He may also hand out access rights, but **only those he holds himself** —
otherwise one tick would create a second technical administrator and the
gate would be open until the next restart. The technical administrator's
login can never be taken over by renaming another account to it.
"""

import logging

from odoo import Command, api, models
from odoo.exceptions import AccessError

from .cb_limited_admin import TECH_ADMIN_GROUP
from .cb_tech_admin import (
    LIMITED_ADMIN_ONLY,
    TECH_ADMIN_LOGIN,
    TECH_ADMIN_ONLY,
    is_limited_admin,
    is_open_policy,
    is_tech_admin,
    tech_admin_ids,
)

_logger = logging.getLogger(__name__)

#: The domain that keeps the technical administrator out of a list of users.
HIDE_TECH_ADMIN_DOMAIN = [('login', 'not ilike', TECH_ADMIN_LOGIN)]

#: Context keys that mean "this is a list of users, hide it". The keys are
#: Odoo's own (``active_test`` style flags and the ones the web client sets on
#: a search), not a private convention: a caller reads a user without setting
#: any of them, and a list always sets one.
QUIET_CONTEXT_KEYS = (
    'cb_hide_tech_admin',   # set by the Users action, see views/res_users_views.xml
)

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

# Fields a limited administrator may not write on *any* user. Only one is
# left: archiving, which is a deletion the records do not show. Everything
# else — name, e-mail, login, password, language, timezone, company,
# signature — is his to edit, which is what a users list is for.
#
# ``groups_id`` is not in this tuple: it is checked separately, against the
# groups the writer holds himself (see ``_cb_check_granted_groups``).
PROTECTED_FIELDS = (
    'active',           # archiving users — a deletion in all but name
)

LOGIN_HIJACK_LOCKED = (
    "CareerBook security\n"
    "Every account has its own name. The login of the technical administrator "
    "cannot be taken over by another account.\n\n"
    "أمان CareerBook\n"
    "لكل حساب بيانات دخول خاصة به. لا يمكن لحساب آخر أن يأخذ اسم دخول "
    "المسؤول التقني."
)

GRANT_LOCKED = (
    "CareerBook\n"
    "You can only give an account access rights that you hold yourself. One "
    "of the boxes you ticked is above your own level, so nothing was saved.\n\n"
    "CareerBook\n"
    "لا يمكنك منح حساب صلاحية لا تملكها أنت. الصلاحية المطلوبة أعلى من "
    "مستواك، ولذلك لم يُحفظ أي تعديل."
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
        """Refuse what a limited administrator must not do on other accounts.

        Writing a user is otherwise allowed — names, e-mails, passwords,
        languages — because running a project means being able to fix the
        people in it. Two things stay closed: archiving an account, and
        handing out a level the writer does not have.
        """
        blocked = sorted(set(vals) & set(PROTECTED_FIELDS))
        if blocked:
            raise AccessError(LIMITED_ADMIN_ONLY)
        if 'login' in vals and (vals.get('login') or '').strip().lower() \
                == TECH_ADMIN_LOGIN:
            raise AccessError(LOGIN_HIJACK_LOCKED)
        # ``open`` policy: the administrator hands out any access right, which
        # is what "all the permissions" means. Archiving and taking over the
        # technical administrator's login stay refused in both policies.
        if 'groups_id' in vals and not is_open_policy(self.env):
            self._cb_check_granted_groups(vals['groups_id'])

    def _cb_check_granted_groups(self, commands):
        """Every group handed out must be one the writer holds himself.

        The comparison is dynamic on purpose: it is made against the writer's
        own groups at the moment of the write, so a group added to the module
        later (or to another module) is closed by default instead of having
        to be listed here.
        """
        env = self.env
        owned = set(env.user.sudo().groups_id.ids)
        tech_group = env.ref(TECH_ADMIN_GROUP, raise_if_not_found=False)
        for user in self.sudo():
            present = set(user.groups_id.ids)
            added = set()
            for command in commands or ():
                if not isinstance(command, (list, tuple)) or not command:
                    continue
                operator = command[0]
                if operator == Command.LINK:
                    added.add(command[1])
                elif operator == Command.SET:
                    added |= set(command[2] or ()) - present
            if tech_group and tech_group.id in added:
                raise AccessError(GRANT_LOCKED)
            if added - owned:
                raise AccessError(GRANT_LOCKED)

    def unlink(self):
        if not self.env.su and self._cb_tech_admin_records():
            raise AccessError(DELETE_LOCKED)
        return super().unlink()

    # ------------------------------------------------------------------
    # The account is readable, but it is not in anybody's list (17.0.2.1.0)
    # ------------------------------------------------------------------
    @api.model
    def _cb_hide_tech_admin_from_lists(self):
        """Whether the technical administrator should be left out right now.

        True for every *non-technical* user in a context that asks for a list
        of users. False inside the code paths that read *a* user: the avatar of
        an employee, the activity on an expense report, ``create_uid``. Those
        go through ``browse`` / ``read`` and must keep working — that is what
        the read bit of the record rule broke.
        """
        if self.env.su or is_tech_admin(self.env):
            return False
        return any(self.env.context.get(key) for key in QUIET_CONTEXT_KEYS)

    # The decorators below follow ``base`` exactly, and that matters:
    # ``call_kw`` dispatches an ``@api.model`` method with the recordset as
    # ``self`` and the arguments as the client sent them, and a *plain* one by
    # taking ``args[0]`` as ids. Drop the decorator and the web client's
    # ``domain`` becomes a list of ids, and the call fails with
    # "missing 1 required positional argument: 'domain'".
    def search(self, domain, offset=0, limit=None, order=None):
        """The list itself, for everything that does not go through a read.

        ``web_search_read`` is the web client's path, but a list can also be
        built from ``search`` — the Settings page's user count, an export, a
        server action — and the account has to stay out of all of them.
        ``browse`` and ``read`` are untouched, so a row that *points* at the
        account still resolves.
        """
        if self._cb_hide_tech_admin_from_lists():
            domain = list(domain or []) + HIDE_TECH_ADMIN_DOMAIN
        return super().search(domain, offset=offset, limit=limit, order=order)

    @api.model
    def web_search_read(self, domain, specification, offset=0, limit=None,
                        order=None, count_limit=None):
        """Keep the account out of the Settings → Users list, and its count."""
        if self._cb_hide_tech_admin_from_lists():
            domain = list(domain or []) + HIDE_TECH_ADMIN_DOMAIN
        return super().web_search_read(
            domain, specification, offset=offset, limit=limit, order=order,
            count_limit=count_limit)

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        if self._cb_hide_tech_admin_from_lists():
            args = list(args or []) + HIDE_TECH_ADMIN_DOMAIN
        return super().name_search(name, args=args, operator=operator, limit=limit)

    @api.model
    def search_read(self, domain=None, fields=None, offset=0, limit=None,
                    order=None):
        """Cover the call that does not go through ``web_search_read``."""
        if self._cb_hide_tech_admin_from_lists():
            domain = list(domain or []) + HIDE_TECH_ADMIN_DOMAIN
        return super().search_read(
            domain=domain, fields=fields, offset=offset, limit=limit, order=order)

    @api.model
    def search_count(self, domain, limit=None):
        # ``domain``, not ``args``: the keyword is used by callers and by
        # ``_search``'s callers, and a wrong parameter name fails at runtime
        # rather than at import time.
        if self._cb_hide_tech_admin_from_lists():
            domain = list(domain or []) + HIDE_TECH_ADMIN_DOMAIN
        return super().search_count(domain, limit=limit)
