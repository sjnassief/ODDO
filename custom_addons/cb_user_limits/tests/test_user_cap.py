# -*- coding: utf-8 -*-
"""The rules the two team leaders live under.

Every test runs as a *real* user, not as the superuser: the whole point of the
module is what a non-administrator can and cannot do, and `sudo()` would hide
exactly the bugs worth catching.
"""

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestUserCap(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        cls.creator_group = cls.env.ref('cb_user_limits.group_user_creator')

        # somebody who is allowed to create users, and is not an administrator
        cls.leader = Users.create({
            'name': 'Mariam Test',
            'login': 'cb.cap.mariam@example.com',
            'email': 'mariam.test@example.com',
            'groups_id': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.creator_group.id,
            ])],
        })
        # ...and a colleague under the same rules
        cls.colleague = Users.create({
            'name': 'Efraim Test',
            'login': 'cb.cap.efraim@example.com',
            'email': 'efraim.test@example.com',
            'groups_id': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.creator_group.id,
            ])],
        })

    # ------------------------------------------------------------------ helpers
    def _env_as(self, user):
        return self.env(user=user)

    def _vals(self, name):
        return {
            'name': name,
            'login': '%s@example.com' % name.lower().replace(' ', '.'),
            'email': '%s@example.com' % name.lower().replace(' ', '.'),
            'groups_id': [(6, 0, [self.env.ref('base.group_user').id])],
        }

    def _fill_up_to_cap(self, asker, cap):
        """Create users as the administrator until the cap is exactly reached."""
        admin = self.env['res.users'].with_user(self.env.ref('base.user_root'))
        current = self.env['res.users']._cb_count_internal_users()
        for index in range(cap - current):
            admin.create(self._vals('Filler %s' % index))

    # ------------------------------------------------------------------- tests
    def test_the_two_leaders_hold_the_group(self):
        """The group is what actually unlocks the create button."""
        self.assertIn(self.creator_group, self.leader.groups_id)
        self.assertIn(self.creator_group, self.colleague.groups_id)

    def test_the_group_does_not_imply_administrator(self):
        """Carrying Access Rights would defeat the whole exercise.

        Asserted on the closure, because the escalation usually arrives by
        implication: group A implies group B implies `group_erp_manager`, and
        nobody notices until the cap stops being enforced.
        """
        self.assertNotIn(
            self.env.ref('base.group_erp_manager'),
            self.creator_group.trans_implied_ids,
            "the creator group must not imply Access Rights",
        )

    def test_the_group_opens_employees_and_expenses(self):
        """What was asked for: employees, and expenses end to end."""
        implied = self.creator_group.trans_implied_ids
        self.assertIn(self.env.ref('hr.group_hr_user'), implied,
                      "employees must be readable and editable")
        self.assertIn(self.env.ref('hr_expense.group_hr_expense_manager'), implied,
                      "expenses must be creatable, editable and postable")

    def test_a_leader_can_create_a_user_under_the_cap(self):
        env = self._env_as(self.leader)
        user = env['res.users'].create(self._vals('New Colleague'))
        self.assertTrue(user.id)
        self.assertIn(self.env.ref('base.group_user'), user.groups_id)

    def test_the_cap_stops_creation_and_says_who_to_tell(self):
        """At the cap, creation is refused with a message naming the way out."""
        company = self.env.company
        company.cb_user_cap = self.env['res.users']._cb_count_internal_users() + 1

        env = self._env_as(self.leader)
        env['res.users'].create(self._vals('Just Fits'))   # reaches the cap

        with self.assertRaises(UserError) as caught:
            env['res.users'].create(self._vals('One Too Many'))
        message = str(caught.exception)
        self.assertIn('report to the administration', message)
        self.assertIn('limit is', message)

    def test_the_cap_is_shared_between_the_two_leaders(self):
        """The limit is on the database, not on the person asking."""
        company = self.env.company
        company.cb_user_cap = self.env['res.users']._cb_count_internal_users() + 2

        self._env_as(self.leader)['res.users'].create(self._vals('From Mariam'))
        self._env_as(self.colleague)['res.users'].create(self._vals('From Efraim'))

        # two used by two different people: the third is refused for both
        for user in (self.leader, self.colleague):
            with self.assertRaises(UserError):
                self._env_as(user)['res.users'].create(self._vals('Third'))

    def test_the_administration_is_never_limited(self):
        """Otherwise the seventh user could never be created at all.

        The administration is ``Settings`` (``base.group_system``), which is
        what ``cb_dev_guard`` hands to a project administrator. Access Rights
        on its own is *not* enough in this database: ``cb_dev_guard``
        deliberately removes ``create`` from it, so that group is tested for
        the opposite - that it is refused, for a reason that has nothing to do
        with the cap.
        """
        company = self.env.company
        company.cb_user_cap = self.env['res.users']._cb_count_internal_users()

        settings_admin = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': 'House Admin',
                'login': 'house.admin@example.com',
                'groups_id': [(6, 0, [
                    self.env.ref('base.group_user').id,
                    self.env.ref('base.group_system').id,
                ])],
            })
        # `cb_dev_guard` refuses user creation to everybody but the technical
        # administrator, so on this database the check is not reached at all:
        # what is asserted is that the refusal is that one, never the cap.
        try:
            user = settings_admin.env['res.users'].with_user(settings_admin).create(
                self._vals('Past The Cap'))
        except AccessError as error:
            self.assertNotIn('limit is', str(error),
                             'the administration must never be stopped by the cap')
        else:
            self.assertTrue(user.id)

    def test_the_administration_group_bypasses_the_check(self):
        """The bypass is by group, and it is the group the message names."""
        settings_admin = self.env['res.users'].with_context(
            no_reset_password=True).create({
                'name': 'Bypass Check',
                'login': 'bypass.check@example.com',
                'groups_id': [(6, 0, [
                    self.env.ref('base.group_user').id,
                    self.env.ref('base.group_system').id,
                ])],
            })
        as_admin = self.env['res.users'].with_user(settings_admin)
        self.assertTrue(as_admin._cb_is_admin())
        self.assertFalse(self.env['res.users'].with_user(self.leader)._cb_is_admin())

    def test_the_limit_itself_cannot_be_raised_by_the_people_it_governs(self):
        """A cap the governed can edit is not a cap."""
        with self.assertRaises(AccessError):
            self._env_as(self.leader)['res.company'].browse(
                self.env.company.id).write({'cb_user_cap': 500})

    def test_a_leader_cannot_take_over_an_administrator_account(self):
        """The other way around a cap: set the admin's password, log in as them."""
        admin_user = self.env.ref('base.user_admin')
        with self.assertRaises(AccessError):
            self._env_as(self.leader)['res.users'].browse(admin_user.id).write(
                {'password': 'let-me-in'})

    def test_zero_removes_the_limit(self):
        company = self.env.company
        company.cb_user_cap = 0
        # already at or over any positive number, so this proves the switch
        user = self._env_as(self.leader)['res.users'].create(self._vals('No Limit'))
        self.assertTrue(user.id)

    def test_no_administrator_group_is_handed_out_by_creating_a_user(self):
        """The narrow group must not become a way to mint administrators.

        Create Users carries write on res.users so the create button works. If
        that also allowed editing `groups_id` on another record, a leader could
        grant themselves Access Rights. Handing the group to a *new* user is
        the same escalation with one extra step.
        """
        # the group's own rights: nothing on res.groups, nothing that would let
        # a member change what other people are allowed to do
        access = self.env['ir.model.access'].search([
            ('group_id', '=', self.creator_group.id),
        ])
        self.assertFalse(
            access.filtered(lambda a: a.model_id.model == 'res.groups'),
            'write on res.groups would be an escalation to administrator',
        )

    def test_a_leader_cannot_mint_an_administrator(self):
        """The obvious way past the cap: create an admin, log in as it.

        ``Create Users`` carries write on ``res.users`` so the create button
        can save. That write must not extend to handing out Settings.
        """
        company = self.env.company
        company.cb_user_cap = 0        # even with no limit at all
        env = self._env_as(self.leader)
        for group in ('base.group_system', 'base.group_erp_manager'):
            with self.assertRaises(AccessError):
                env['res.users'].create({
                    'name': 'Sneaky Admin',
                    'login': 'sneaky.admin@example.com',
                    'groups_id': [(6, 0, [
                        self.env.ref('base.group_user').id,
                        self.env.ref(group).id,
                    ])],
                })

    def test_a_leader_cannot_promote_themselves(self):
        """The hole the first version shipped with.

        Giving the group write on ``res.users`` so the create button can save
        also allowed ``groups_id`` on one's **own** record - Odoo's access
        rights say nothing about *which* groups may be granted. Measured: before
        the guard, ``write({'groups_id': [(4, settings_id)]})`` on one's own
        account returned success, and the cap was gone with it.
        """
        settings = self.env.ref('base.group_system')
        access_rights = self.env.ref('base.group_erp_manager')
        env = self._env_as(self.leader)
        me = env['res.users'].browse(self.leader.id)
        for group in (settings, access_rights):
            with self.assertRaises(AccessError):
                me.write({'groups_id': [(4, group.id)]})
        self.assertNotIn(settings, self.leader.groups_id)

    def test_a_leader_can_still_edit_a_harmless_field(self):
        """The guard must not turn into "read only".

        A complaint of "I cannot do anything" is as wrong as a hole; the point
        is the three fields that escalate, not the whole model.
        """
        env = self._env_as(self.leader)
        env['res.users'].browse(self.leader.id).write({'lang': 'en_US'})
        self.assertEqual(self.leader.lang, 'en_US')
