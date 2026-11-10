# -*- coding: utf-8 -*-
"""Cap how many users a non-administrator may create.

Odoo guards user creation with ``base.group_erp_manager`` and nothing else.
That group is administrator in all but name - a member can edit groups and so
grant themselves anything - which is why the two people who need to add a
colleague cannot simply be given it.

So the create button is granted through a narrow group, and the limit is
enforced here instead:

* the cap is a number on the company (6 by default, each company its own);
* it counts the **active internal users of the database**, portal and public
  users excluded - an e-commerce shop can hold thousands of those and they are
  not people who log into the back end;
* it only applies to people who are *not* administrators. Access Rights and
  Settings holders are the "administration" the message tells people to
  report to, so they can always create a user; without that exception the
  seventh user could never be created at all.

The check runs in ``create`` rather than as a record rule on purpose. A record
rule would have to count rows, and a rule that counts rows has to be careful
never to hide a user's own record - a user who cannot read their own row
cannot log in. Counting and refusing is unambiguous, and it produces a message
that says what to do next.

Why ``write`` is guarded too
----------------------------
Giving somebody ``write`` on ``res.users`` so the create button can save is
also giving them a way *around* the cap, and the first version of this module
had exactly that hole: the person holding the group could write
``groups_id`` on **their own record** and hand themselves Settings, because
Odoo's access rights say nothing about which groups may be granted - it relies
on only administrators having write on users at all. Measured, not assumed:
before the guard, granting ``base.group_system`` to oneself returned success.

So the three fields that make an account more powerful than the writer are
refused, on every record including one's own: ``groups_id`` (escalation),
``active`` (archiving an administrator is a deletion in all but name) and
``password`` on somebody else (taking an account over). Everything else on a
user - name, e-mail, language, timezone - stays editable, because running a
team means being able to fix the people in it.
"""

from odoo import _, api, models
from odoo.exceptions import AccessError, UserError

#: Holdings that make somebody "the administration": they bypass every check.
ADMIN_GROUPS = ('base.group_erp_manager', 'base.group_system')

#: Name of the narrow group that may use the create button.
CREATOR_GROUP = 'cb_user_limits.group_user_creator'

#: Groups that must never be handed out by the creator group.
ESCALATION_GROUPS = ('base.group_erp_manager', 'base.group_system')


class ResUsers(models.Model):
    _inherit = 'res.users'

    # ------------------------------------------------------------------
    # Who and how many
    # ------------------------------------------------------------------
    @api.model
    def _cb_is_admin(self):
        """True for the users the cap does not apply to."""
        if self.env.su:
            # module installation, the OdooBot and anything else running as
            # superuser: a data check must never block the framework
            return True
        return any(self.env.user.has_group(group) for group in ADMIN_GROUPS)

    @api.model
    def _cb_is_capped(self):
        """True for somebody who is under this module's rules."""
        if self._cb_is_admin():
            return False
        return self.env.user.has_group(CREATOR_GROUP)

    @api.model
    def _cb_user_cap(self):
        """The limit, in users. Zero disables the check entirely."""
        return self.env.company.cb_user_cap or 0

    @api.model
    def _cb_count_internal_users(self):
        """Active internal users, excluding Odoo's own template users.

        ``sudo()`` on purpose: the ``user rule`` hides portal users from an
        ordinary internal user, so without it the count would depend on who is
        looking and two people would be told two different numbers.
        """
        templates = self.env['res.users']
        for xmlid in ('base.default_user', 'base.template_portal_user_id',
                      'base.public_user'):
            templates |= self.env.ref(xmlid, raise_if_not_found=False)
        return self.sudo().search_count([
            ('share', '=', False),
            ('active', '=', True),
            ('id', 'not in', templates.ids),
        ])

    @api.model
    def _cb_check_user_cap(self, count=1):
        """Raise unless ``count`` more users still fit under the cap."""
        if self._cb_is_admin():
            return
        cap = self._cb_user_cap()
        if not cap:
            return
        current = self._cb_count_internal_users()
        if current + count > cap:
            raise UserError(_(
                "You cannot create this user: the limit is %(cap)s active "
                "users and there are already %(current)s.\n\n"
                "Please report to the administration so they can raise the "
                "limit or create the user for you.",
                cap=cap,
                current=current,
            ))

    # ------------------------------------------------------------------
    # Creation
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        if not self._cb_is_capped():
            return super().create(vals_list)

        # check first: nothing may be written for a user that will be refused
        self._cb_check_user_cap(len(vals_list))
        self._cb_check_groups_not_escalated(vals_list)

        # A user is born from a partner: `res.partner` is created by the form
        # and `res.users.partner_id` is required. The "Create Users" group is
        # given create on partners but deliberately not write, and linking a
        # partner to a login writes to it. Doing the one request as superuser,
        # *after* the two checks above, closes that gap without handing out
        # write access on the address book.
        return super(ResUsers, self.sudo()).create(vals_list)

    @api.model
    def _cb_check_groups_not_escalated(self, vals_list):
        """Refuse a new user that carries an administrator group.

        Checked on the values rather than on the created record, so nothing is
        written at all when the request is refused.
        """
        forbidden = self.env['res.groups']
        for xmlid in ESCALATION_GROUPS:
            forbidden |= self.env.ref(xmlid, raise_if_not_found=False)
        if not forbidden:
            return
        for vals in vals_list:
            for command in vals.get('groups_id') or ():
                granted = self._cb_escalating(command, forbidden)
                if granted:
                    raise AccessError(_(
                        "You cannot give a user the group \"%(group)s\": that "
                        "is an administrator's right.\n\n"
                        "Please report to the administration.",
                        group=granted[0].display_name,
                    ))

    @api.model
    def _cb_escalating(self, command, forbidden):
        """The forbidden groups a single x2many command would grant."""
        if not isinstance(command, (list, tuple)) or not command:
            return forbidden.browse()
        operator = command[0]
        if operator == 4 and command[1] in forbidden.ids:
            return forbidden.browse(command[1])
        if operator == 6:
            return forbidden.browse(
                [gid for gid in (command[2] or ()) if gid in forbidden.ids])
        return forbidden.browse()

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------
    def write(self, vals):
        if not self.env.su:
            self._cb_check_capped_write(vals)
        return super().write(vals)

    def _cb_check_capped_write(self, vals):
        """Refuse what would let a capped user climb above the cap."""
        if not self._cb_is_capped():
            return
        if 'cb_user_cap' in vals:
            # a limit the people it governs can edit is not a limit
            raise AccessError(_(
                "Only an administrator can change the user creation limit. "
                "Please report to the administration."
            ))
        if 'groups_id' in vals:
            # the hole this guard exists for: write on `res.users` must not
            # turn into "give myself Settings", not even on one's own record
            forbidden = self.env['res.groups']
            for xmlid in ESCALATION_GROUPS:
                forbidden |= self.env.ref(xmlid, raise_if_not_found=False)
            for command in vals['groups_id'] or ():
                granted = self._cb_escalating(command, forbidden)
                if granted:
                    raise AccessError(_(
                        "You cannot give the group \"%(group)s\" to an "
                        "account: that is an administrator's right.\n\n"
                        "Please report to the administration.",
                        group=granted[0].display_name,
                    ))
        if 'active' in vals and not vals['active']:
            # archiving users is a deletion nobody sees in the list
            raise AccessError(_(
                "Only an administrator can archive an account. Please report "
                "to the administration."
            ))
        if 'password' in vals and (self - self.env.user):
            # taking an account over is the other way around the cap
            raise AccessError(_(
                "You can only change your own password. Ask the "
                "administration to reset another user's password."
            ))
