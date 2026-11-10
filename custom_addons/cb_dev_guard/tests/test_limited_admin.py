# -*- coding: utf-8 -*-
"""Limited administrators: Settings without the switches that matter.

The suite checks the three enforcement layers separately, because each of
them is what stops a different kind of attempt:

* ``ir.model.access`` — no user creation/deletion, no website writing;
* ``res.users.write`` — editing anybody (name, e-mail, password, language) is
  allowed, but granting a level above one's own and archiving are not;
* ``models/cb_limited_admin.py`` — the group/menu reconciliation that makes
  the UI match (Apps, Technical, Website) and that a restart cannot undo.
"""

import ast
import os
import re
import time
from types import SimpleNamespace
from unittest.mock import patch

from ..models import (
    ir_http as guard_http,
    ir_module_module as module_guard,
    security_guard,
)

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user, tagged

from ..models import cb_limited_admin, cb_tech_admin

TECH_LOGIN = 'me@shadyjad.com'


COMMENT_RE = re.compile(r'<!--.*?-->', re.DOTALL)


def _xml_without_comments(source):
    """Drop XML comments: our files document the *wrong* snippets too."""
    return COMMENT_RE.sub('', source)


@tagged('post_install', '-at_install')
class TestLimitedAdmin(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group_tech = cls.env.ref('cb_dev_guard.group_tech_admin')
        cls.group_system = cls.env.ref('base.group_system')

        # The account the policy is built around. Created here because a test
        # database has no real technical administrator.
        cls.tech_admin = new_test_user(
            cls.env, login=TECH_LOGIN, groups='base.group_system',
            name='Technical Administrator')
        # A run-of-the-mill Settings administrator: exactly what a customer
        # DB has after `mariem@admin.com`-style accounts are created.
        cls.limited = new_test_user(
            cls.env, login='limited.admin@example.com',
            groups='base.group_system,base.group_erp_manager',
            name='Limited Administrator')
        cls.other = new_test_user(
            cls.env, login='someone@example.com', groups='base.group_user',
            name='Somebody')

        cls.policy = cls.env['cb.limited.admin']

        # 17.0.2.0.0 made ``open`` the default policy: Settings administrators
        # keep every permission, and only the Apps/Technical menus, developer
        # mode and user creation/deletion stay closed. This class is the
        # *strict* policy's suite — it is still supported and still tested, so
        # it pins the parameter instead of relying on the default.
        cls.env['ir.config_parameter'].sudo().set_param(
            cb_tech_admin.ACCESS_POLICY_PARAM,
            cb_tech_admin.ACCESS_POLICY_STRICT)

    def setUp(self):
        super().setUp()
        # Each test starts from a clean policy so the assertions are absolute.
        self.policy.cb_apply()

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _as_web_request(self):
        """Pretend the code runs inside an HTTP request.

        The guards deliberately stand down without a request (CLI installs,
        cron, module data loading), so the only way to exercise them in a
        TransactionCase is to give the module a truthy ``request``.
        """
        return patch.object(cb_tech_admin, 'request', object())

    def test_module_gate_uses_operation_cursor_and_request_identity(self):
        # The request environment intentionally has no user record or cursor:
        # accessing them during a registry update could block on its own locks.
        fake_request = SimpleNamespace(
            env=SimpleNamespace(uid=self.tech_admin.id),
            session={'cb_dev_unlock_until': time.time() + 60},
        )
        module = self.env['ir.module.module'].sudo().search([], limit=1)
        with patch.object(module_guard, 'request', fake_request), \
             patch.object(guard_http, 'request', fake_request):
            self.assertTrue(module.write({}))
            fake_request.session['cb_dev_unlock_until'] = 0
            with self.assertRaises(AccessError):
                module.write({})
            fake_request.session['cb_dev_unlock_until'] = time.time() + 60
            fake_request.env.uid = self.limited.id
            with self.assertRaises(AccessError):
                module.write({})

    # ------------------------------------------------------------------
    # group & menu reconciliation
    # ------------------------------------------------------------------
    def test_group_holds_only_the_technical_administrator(self):
        self.assertEqual(self.group_tech.users, self.tech_admin)
        self.assertNotIn(self.limited, self.group_tech.users)

    def test_technical_administrator_keeps_settings(self):
        self.assertTrue(self.tech_admin.has_group('base.group_system'))

    def test_apps_and_technical_menus_are_technical_administrator_only(self):
        for xmlid in ('base.menu_management', 'base.menu_custom'):
            menu = self.env.ref(xmlid)
            self.assertEqual(
                menu.groups_id, self.group_tech,
                "%s must only be offered to the technical administrator" % xmlid)

    def test_policy_is_idempotent(self):
        self.assertEqual(
            self.policy.cb_apply(), {},
            "a second run must find nothing to change — otherwise every boot "
            "would rewrite the database")

    def test_revoked_group_is_removed_from_limited_administrator(self):
        self.limited.write({
            'groups_id': [Command.link(self.env.ref('base.group_no_one').id)],
        })
        self.policy.cb_apply()
        self.assertNotIn(
            self.env.ref('base.group_no_one'), self.limited.groups_id,
            "Technical Features must not survive the next reconciliation")

    def test_revoked_groups_step_reports_what_it_revoked(self):
        """The step died on KeyError('complete_name') *before* its write.

        Read: ``res.groups`` has ``full_name`` in Odoo 17 — ``complete_name``
        is a field of ``ir.ui.menu``. The exception was raised while the log
        line was being built, i.e. before ``groups_id`` was written, so the
        step reported itself as failed on every boot and revoked nothing.
        """
        no_one = self.env.ref('base.group_no_one')
        self.limited.write({'groups_id': [Command.link(no_one.id)]})
        changes = self.policy.cb_apply()
        self.assertNotIn(no_one, self.limited.groups_id)
        self.assertIn('revoked_groups', changes)
        self.assertIn(self.limited.login, changes['revoked_groups'])
        self.assertTrue(changes['revoked_groups'][self.limited.login])

    def test_group_names_are_read_the_way_odoo_17_spells_them(self):
        names = cb_limited_admin._group_names(self.env.ref('base.group_no_one'))
        self.assertTrue(names, "a group must have a readable name")
        self.assertTrue(all(names), names)

    def test_technical_administrator_keeps_revoked_group(self):
        self.tech_admin.write({
            'groups_id': [Command.link(self.env.ref('base.group_no_one').id)],
        })
        self.policy.cb_apply()
        self.assertIn(self.env.ref('base.group_no_one'), self.tech_admin.groups_id)

    # ------------------------------------------------------------------
    # user creation / deletion (ir.model.access)
    # ------------------------------------------------------------------
    def test_limited_administrator_cannot_create_users(self):
        self.assertFalse(
            self.env['res.users']
            .with_user(self.limited)
            .check_access_rights('create', raise_exception=False))
        with self.assertRaises(AccessError):
            new_test_user(self.env(user=self.limited),
                          login='created-by-limited@example.com',
                          groups='base.group_user')

    def test_limited_administrator_cannot_delete_users(self):
        self.assertFalse(
            self.env['res.users']
            .with_user(self.limited)
            .check_access_rights('unlink', raise_exception=False))

    def test_limited_administrator_can_still_edit_users(self):
        self.env['res.users'].with_user(self.limited).browse(
            self.other.id).write({'name': 'Renamed by the admin'})
        self.assertEqual(self.other.name, 'Renamed by the admin')

    def test_technical_administrator_can_create_users(self):
        user = new_test_user(self.env(user=self.tech_admin),
                             login='created-by-tech@example.com',
                             groups='base.group_user')
        self.assertTrue(user.id)

    # ------------------------------------------------------------------
    # protected fields (res.users.write)
    # ------------------------------------------------------------------
    def test_limited_administrator_cannot_change_groups(self):
        with self._as_web_request(), self.assertRaises(AccessError):
            self.env['res.users'].with_user(self.limited).browse(
                self.other.id).write({'groups_id': [Command.link(
                    self.group_system.id)]})

    def test_limited_administrator_can_change_own_password(self):
        # Preferences > Change Password targets the user himself, which is
        # harmless and must keep working.
        with self._as_web_request():
            self.env['res.users'].with_user(self.limited).browse(
                self.limited.id).write({'password': 'a-new-password'})

    def test_limited_administrator_cannot_reset_somebody_elses_password(self):
        with self._as_web_request(), self.assertRaises(AccessError):
            self.env['res.users'].with_user(self.limited).browse(
                self.other.id).write({'password': 'nope'})

    def test_limited_administrator_cannot_archive_users(self):
        with self._as_web_request(), self.assertRaises(AccessError):
            self.env['res.users'].with_user(self.limited).browse(
                self.other.id).write({'active': False})

    def test_limits_do_not_apply_without_a_request(self):
        # CLI / cron / data loading: the deploy must keep working.
        self.env['res.users'].browse(self.other.id).write(
            {'groups_id': [Command.link(self.env.ref('base.group_user').id)]})
        self.assertIn(self.env.ref('base.group_user'), self.other.groups_id)

    def test_technical_administrator_is_not_limited(self):
        with self._as_web_request():
            self.env['res.users'].with_user(self.tech_admin).browse(
                self.other.id).write({'login': 'renamed@example.com'})
        self.assertEqual(self.other.login, 'renamed@example.com')

    def test_settings_app_is_moved_back_to_the_root(self):
        """A Settings app nested under the Apps menu would vanish with it."""
        settings = self.env.ref('base.menu_administration')
        apps = self.env.ref('base.menu_management')
        settings.parent_id = apps.id
        changes = self.policy.cb_apply()
        self.assertIn('settings_menu', changes)
        self.assertFalse(settings.parent_id)

    def test_limited_administrator_cannot_join_the_technical_group(self):
        """The obvious escalation: add yourself to the technical group."""
        with self._as_web_request(), self.assertRaises(AccessError):
            self.group_tech.with_user(self.limited).write(
                {'users': [Command.link(self.limited.id)]})

    def test_limited_administrator_cannot_rewrite_implications(self):
        with self._as_web_request(), self.assertRaises(AccessError):
            self.group_tech.with_user(self.limited).write(
                {'implied_ids': [Command.link(
                    self.env.ref('base.group_user').id)]})

    def test_limited_administrator_cannot_create_a_bridge_group(self):
        with self._as_web_request(), self.assertRaises(AccessError):
            self.env['res.groups'].with_user(self.limited).create(
                {'name': 'Bridge', 'implied_ids': [Command.link(
                    self.group_tech.id)]})

    def test_ordinary_group_writes_still_work(self):
        """Settings toggles write business groups, not the power ones."""
        plain = self.env['res.groups'].create({'name': 'Report Readers'})
        with self._as_web_request():
            plain.with_user(self.limited).write(
                {'users': [Command.link(self.other.id)]})
        self.assertIn(self.other, plain.users)

    def test_never_hides_an_ancestor_of_the_settings_app(self):
        settings = self.env.ref('base.menu_administration')
        apps = self.env.ref('base.menu_management')
        self.policy.cb_restore()
        settings.parent_id = apps.id
        Cb = cb_limited_admin.CbLimitedAdmin
        with patch.object(Cb, '_cb_step_settings_menu', return_value=False), \
                patch.object(Cb, '_cb_verify_settings_visible', return_value=False):
            self.policy.cb_apply()
        self.assertEqual(
            apps.groups_id, self.group_system,
            "the Apps menu must not be hidden while the Settings app is "
            "nested under it")

    # ------------------------------------------------------------------
    # granting Settings (no database script)
    # ------------------------------------------------------------------
    def test_admin_group_grants_the_settings_app(self):
        group = self.env.ref('cb_dev_guard.group_limited_admin')
        # `base.group_erp_manager` alone shows the Settings menu but not
        # General Settings, which `base_setup` declares with group_system.
        self.assertIn(self.env.ref('base.group_system'), group.implied_ids)

    def test_ticking_the_box_in_the_interface_is_enough(self):
        """The normal way: a technical administrator ticks the box, once."""
        staff = new_test_user(self.env, login='ticked@example.com',
                              groups='base.group_user')
        self.assertFalse(staff.has_group('base.group_system'))
        self.env.ref('cb_dev_guard.group_limited_admin').write(
            {'users': [Command.link(staff.id)]})
        self.assertTrue(staff.has_group('base.group_system'))
        # …and the policy keeps it, boot after boot, without removing it.
        for _ in range(2):
            self.policy.cb_apply()
            self.assertIn(self.env.ref('cb_dev_guard.group_limited_admin'),
                          staff.groups_id)
            self.assertTrue(staff.has_group('base.group_system'))
        # The limits apply to a hand-ticked administrator too: no Technical
        # menus, no Apps menu (only the technical group keeps it).
        self.assertFalse(staff.has_group('base.group_no_one'))
        self.assertNotIn(self.env.ref('base.group_system'),
                         self.env.ref('base.menu_management').groups_id)
        if 'website' in self.env:
            self.assertFalse(
                staff.has_group('website.group_website_designer'))

    def test_configured_admin_gets_the_settings_group(self):
        staff = new_test_user(self.env, login='staff@example.com',
                              groups='base.group_user')
        self.assertFalse(staff.has_group('base.group_system'))
        self.env['ir.config_parameter'].sudo().set_param(
            cb_limited_admin.ADMINS_PARAM, 'staff@example.com')
        changes = self.policy.cb_apply()
        self.assertIn('admins', changes)
        self.assertIn(self.env.ref('cb_dev_guard.group_limited_admin'),
                      staff.groups_id)
        self.assertTrue(
            staff.has_group('base.group_system'),
            "Settings is what the Settings app requires")

    def test_nothing_is_granted_without_configuration(self):
        """No variable, no parameter: the policy grants nothing by itself."""
        staff = new_test_user(self.env, login='plain@example.com',
                              groups='base.group_user')
        self.assertNotIn('admins', self.policy.cb_apply())
        self.assertFalse(staff.has_group('base.group_system'))
        self.assertNotIn(self.env.ref('cb_dev_guard.group_limited_admin'),
                         staff.groups_id)

    def test_environment_admin_list_is_applied(self):
        staff = new_test_user(self.env, login='staff2@example.com',
                              groups='base.group_user')
        with patch.dict(os.environ,
                        {cb_limited_admin.ADMINS_ENV_VAR: 'staff2@example.com'}):
            self.policy.cb_apply()
        self.assertTrue(staff.has_group('base.group_system'))

    def test_technical_administrator_is_never_added_to_the_admin_group(self):
        with patch.dict(os.environ,
                        {cb_limited_admin.ADMINS_ENV_VAR: TECH_LOGIN}):
            self.policy.cb_apply()
        self.assertNotIn(self.env.ref('cb_dev_guard.group_limited_admin'),
                         self.tech_admin.groups_id)

    def test_unknown_admin_login_does_not_break_the_policy(self):
        self.env['ir.config_parameter'].sudo().set_param(
            cb_limited_admin.ADMINS_PARAM, 'nobody@example.com')
        changes = self.policy.cb_apply()
        self.assertNotIn('admins', changes)

    def test_new_user_does_not_inherit_the_website_designer(self):
        if 'website' not in self.env:
            self.skipTest("website is not installed in this database")
        designer = self.env.ref('website.group_website_designer')
        # `website` gives the template its designer group, and Odoo copies the
        # template into every new internal user.
        self.env.ref('base.default_user').write(
            {'groups_id': [Command.link(designer.id)]})
        fresh = self.env['res.users'].create(
            {'name': 'Fresh Administrator', 'login': 'fresh@example.com'})
        self.assertNotIn(designer, fresh.groups_id)

    def test_system_accounts_are_left_alone(self):
        public = self.env.ref('base.public_user')
        no_one = self.env.ref('base.group_no_one')
        public.write({'groups_id': [Command.link(no_one.id)]})
        self.policy.cb_apply()
        self.assertIn(no_one, public.groups_id)

    # ------------------------------------------------------------------
    # what a limited administrator may edit on other accounts (17.0.1.6.0)
    # ------------------------------------------------------------------
    def test_limited_administrator_can_edit_names_and_passwords(self):
        with self._as_web_request():
            self.env['res.users'].with_user(self.limited).browse(
                self.other.id).write({
                    'name': 'Renamed by the admin',
                    'login': 'renamed.someone@example.com',
                    'password': 'a-password-they-will-change',
                })
        self.assertEqual(self.other.name, 'Renamed by the admin')
        self.assertEqual(self.other.login, 'renamed.someone@example.com')

    def test_limited_administrator_cannot_archive_a_user(self):
        """Archiving is the deletion the records still show."""
        with self._as_web_request(), self.assertRaises(AccessError):
            self.env['res.users'].with_user(self.limited).browse(
                self.other.id).write({'active': False})

    def test_limited_administrator_can_grant_a_group_he_holds(self):
        business = self.env['res.groups'].create({'name': 'Sales Manager'})
        self.limited.write({'groups_id': [Command.link(business.id)]})
        with self._as_web_request():
            self.env['res.users'].with_user(self.limited).browse(
                self.other.id).write(
                    {'groups_id': [Command.link(business.id)]})
        self.assertIn(business, self.other.groups_id)

    def test_limited_administrator_cannot_grant_a_level_above_his(self):
        with self._as_web_request(), self.assertRaises(AccessError):
            self.env['res.users'].with_user(self.limited).browse(
                self.other.id).write({'groups_id': [Command.link(
                    self.group_tech.id)]})

    def test_limited_administrator_cannot_grant_to_himself(self):
        """The same rule from the other side: no self-promotion."""
        business = self.env['res.groups'].create({'name': 'Warehouse Manager'})
        with self._as_web_request(), self.assertRaises(AccessError):
            self.env['res.users'].with_user(self.limited).browse(
                self.limited.id).write(
                    {'groups_id': [Command.link(business.id)]})

    def test_technical_administrator_login_cannot_be_taken(self):
        with self._as_web_request(), self.assertRaises(AccessError):
            self.env['res.users'].with_user(self.limited).browse(
                self.other.id).write({'login': TECH_LOGIN})

    def test_technical_administrator_is_invisible_to_a_limited_administrator(self):
        """Not in his list, and not in the count the Settings page shows."""
        # The Users action sets this flag; without it the account is readable
        # but not listed (see `_cb_hide_tech_admin_from_lists`).
        Users = self.env['res.users'].with_user(self.limited).with_context(
            cb_hide_tech_admin=True)
        self.assertFalse(Users.search([('login', '=', TECH_LOGIN)]))
        self.assertNotIn(self.tech_admin,
                         Users.search([('id', 'in', [self.tech_admin.id])]))
        plain = self.env['res.users'].with_user(self.limited)
        self.assertNotIn(self.tech_admin,
                         plain.browse(plain.search([], limit=1000)))

    def test_the_users_action_asks_the_model_to_hide_the_account(self):
        """The flag has to be set *somewhere*, or the list shows him again."""
        action = self.env.ref('base.action_res_users')
        self.assertIn('cb_hide_tech_admin', action.context or '')
        self.assertIn('search_default_filter_no_share', action.context,
                      "Odoo's own default must survive the override")

    def test_the_technical_administrator_is_readable_so_lists_do_not_break(self):
        """The bug of 17.0.2.1.0, measured.

        The record rule used to hide the account from *reads*. Every list that
        draws the user behind a row — the activity on an expense report, the
        avatar of a salesperson, ``create_uid`` on any record — then failed
        with

            Sorry, <user> doesn't have 'read' access to: User (res.users)

        on a screen where the account is not even displayed. A fresh
        environment is used on purpose: within one request the record is
        already in cache and the failure would not reproduce.
        """
        fresh = self.env(user=self.limited.id)
        self.assertEqual(
            fresh['res.users'].browse(self.tech_admin.id).name,
            self.tech_admin.name)

    def test_an_expense_report_of_his_opens_for_a_limited_administrator(self):
        """The screen the customer reported: Expenses → All Reports.

        The report belongs to the technical administrator and carries an
        activity assigned to him. Listing it reads his user record for the
        activity, which is exactly what used to raise the AccessError.
        """
        employee = self.env['hr.employee'].create({
            'name': 'Employee of the technical administrator',
            'user_id': self.tech_admin.id,
        })
        sheet = self.env['hr.expense.sheet'].create({
            'name': 'car installment',
            'employee_id': employee.id,
        })
        sheet.activity_schedule('mail.mail_activity_data_todo',
                                user_id=self.tech_admin.id, summary='check')

        # The administrator who was given the section: without the group the
        # record rules of `hr_expense` hide every report that is not his own,
        # and the test would be asserting on an empty list for the wrong
        # reason.
        self.limited.write({'groups_id': [Command.link(
            self.env.ref('cb_dev_guard.group_expenses_admin').id)]})
        fresh = self.env(user=self.limited.id)
        rows = fresh['hr.expense.sheet'].web_search_read(
            [], {'name': {}, 'employee_id': {}, 'activity_ids': {},
                 'total_amount': {}, 'state': {}},
            limit=40)
        self.assertIn(sheet.id, [r['id'] for r in rows['records']])
        # ...and the user behind the row resolves
        self.assertEqual(
            fresh['hr.expense.sheet'].browse(sheet.id).activity_ids.user_id.name,
            self.tech_admin.name)

    def test_the_admin_expense_group_opens_the_section(self):
        """One tick, not three, and the menu condition is satisfied."""
        group = self.env.ref('cb_dev_guard.group_expenses_admin')
        self.assertIn(self.env.ref('hr_expense.group_hr_expense_manager'),
                      group.implied_ids)
        self.assertIn(self.env.ref('account.group_account_user'),
                      group.implied_ids)
        menu = self.env.ref('hr_expense.menu_hr_expense_report')
        self.assertIn(group, menu.groups_id)
        self.assertIn(self.env.ref('account.group_account_user'),
                      menu.groups_id, "the original groups must survive")

    def test_settings_page_count_skips_the_technical_administrator(self):
        settings = self.env['res.config.settings'].new({})
        everyone = self.env['res.users'].sudo().search_count(
            [('share', '=', False)])
        self.assertEqual(settings.active_user_count, everyone - 1,
                         "the technical administrator must not be counted")

    def test_settings_page_hides_invite_and_default_rights(self):
        """Inviting users and the default-rights template are power switches."""
        if 'active_user_count' not in self.env['res.config.settings']._fields:
            self.skipTest("base_setup is not installed in this database")
        view = self.env.ref('base_setup.res_config_settings_view_form')
        arch = self.env['res.config.settings'].get_view(view.id, 'form')['arch']
        self.assertIn('groups="cb_dev_guard.group_tech_admin"', arch)

    # ------------------------------------------------------------------
    # repairs the policy performs on a broken database (17.0.1.6.1)
    # ------------------------------------------------------------------
    def test_missing_default_user_is_recreated(self):
        """`base.default_user` deleted + XML-ID left behind breaks installs."""
        data = self.env['ir.model.data'].sudo().search([
            ('module', '=', 'base'), ('name', '=', 'default_user')], limit=1)
        self.assertTrue(data, "the test database must have the template user")
        # Simulate a hard delete from the SQL side: the row is gone, its
        # XML-ID still points at the old id.
        data.write({'res_id': self.env['res.users'].sudo().search(
            [], order='id desc', limit=1).id + 1000})
        self.assertFalse(self.env.ref('base.default_user').exists())

        changes = self.policy.cb_apply()
        self.assertIn('default_user', changes)
        template = self.env.ref('base.default_user')
        self.assertTrue(template.exists())
        self.assertEqual(template.login, 'default')
        self.assertFalse(template.active)
        self.assertTrue(template.has_group('base.group_user'))

    def test_existing_default_user_is_left_alone(self):
        template = self.env.ref('base.default_user')
        self.assertNotIn('default_user', self.policy.cb_apply())
        self.assertEqual(self.env.ref('base.default_user'), template)

    def test_settings_view_inherits_the_root_form(self):
        """A child of base_setup's view runs before website's — see _combine."""
        view = self.env.ref('cb_dev_guard.view_general_configuration_limited_admin')
        self.assertEqual(view.inherit_id,
                         self.env.ref('base.res_config_settings_view_form'))
        self.assertGreater(view.priority, 20,
                           "it must be applied after website's view (priority 20)")

    def test_settings_view_can_be_combined_for_both_administrators(self):
        """A view spec that matches nothing breaks the whole Settings page."""
        view = self.env.ref('base.res_config_settings_view_form')
        for user in (self.tech_admin, self.limited):
            arch = self.env['res.config.settings'].with_user(
                user).get_view(view.id, 'form')['arch']
            self.assertTrue(arch)

    def test_customer_account_is_never_required(self):
        """A required field in a hidden block blocks every Settings save."""
        view = self.env.ref('base.res_config_settings_view_form')
        for user in (self.tech_admin, self.limited):
            arch = self.env['res.config.settings'].with_user(
                user).get_view(view.id, 'form')['arch']
            for tag in re.findall(r'<field name="auth_signup_uninvited"[^>]*>', arch):
                self.assertNotIn('required="True"', tag,
                                 "a hidden required field makes Settings unsavable")

    def _customer_account_parameter(self):
        settings = self.env['res.config.settings']
        if 'auth_signup_uninvited' not in settings._fields:
            self.skipTest("auth_signup is not installed in this database")
        field = settings._fields['auth_signup_uninvited']
        if not field.config_parameter:
            self.skipTest("another module made the field computed (website)")
        return self.env['ir.config_parameter'].sudo(), field.config_parameter

    def test_customer_account_default_is_never_empty(self):
        """An empty required field makes every Settings save fail.

        The client asks ``default_get`` for the fields of the view and refuses
        to save while a required one has no value, so a parameter holding
        something the selection cannot display has to be coerced here.
        """
        params, parameter = self._customer_account_parameter()
        settings = self.env['res.config.settings']
        for broken in ('', 'garbage', 'b2b '):
            params.set_param(parameter, broken)
            values = settings.default_get(['auth_signup_uninvited'])
            self.assertIn(values.get('auth_signup_uninvited'), ('b2b', 'b2c'),
                          "default_get must never return an unusable value")

    def test_customer_account_is_left_alone_when_valid(self):
        params, parameter = self._customer_account_parameter()
        params.set_param(parameter, 'b2b')
        values = self.env['res.config.settings'].default_get(
            ['auth_signup_uninvited'])
        self.assertEqual(values.get('auth_signup_uninvited'), 'b2b')

    def test_broken_customer_account_parameter_is_repaired(self):
        params, parameter = self._customer_account_parameter()
        params.set_param(parameter, 'garbage')
        changes = self.policy.cb_apply()
        self.assertEqual(params.get_param(parameter), 'b2c')
        self.assertIn('customer_account', changes)

    def test_valid_customer_account_parameter_is_not_touched(self):
        params, parameter = self._customer_account_parameter()
        params.set_param(parameter, 'b2b')
        changes = self.policy.cb_apply()
        self.assertNotIn('customer_account', changes)
        self.assertEqual(params.get_param(parameter), 'b2b')

    # ------------------------------------------------------------------
    # attachments without a mounted volume
    # ------------------------------------------------------------------
    def test_attachments_go_to_the_database_without_a_volume(self):
        """No volume ⇒ the data directory is wiped on every deploy.

        The rows survive in Postgres and the bytes do not, which is a 500 for
        every image. Storing new attachments in the database is the only way to
        keep them when there is nowhere else to put them.
        """
        params = self.env['ir.config_parameter'].sudo()
        param = cb_limited_admin.ATTACHMENT_LOCATION_PARAM
        params.set_param(param, 'file')
        with patch.object(cb_limited_admin, '_data_dir_is_persistent',
                          lambda: False):
            changes = self.policy.cb_apply()
        self.assertEqual(params.get_param(param), 'db')
        self.assertIn('attachment_storage', changes)

    def test_attachments_stay_on_disk_when_a_volume_is_mounted(self):
        params = self.env['ir.config_parameter'].sudo()
        param = cb_limited_admin.ATTACHMENT_LOCATION_PARAM
        params.set_param(param, 'file')
        with patch.object(cb_limited_admin, '_data_dir_is_persistent',
                          lambda: True):
            changes = self.policy.cb_apply()
        self.assertNotIn('attachment_storage', changes)
        self.assertEqual(params.get_param(param), 'file')

    def test_attachment_storage_can_be_forced(self):
        params = self.env['ir.config_parameter'].sudo()
        param = cb_limited_admin.ATTACHMENT_LOCATION_PARAM
        params.set_param(param, 'file')
        with patch.object(cb_limited_admin, '_data_dir_is_persistent',
                          lambda: True), \
                patch.dict(os.environ,
                           {cb_limited_admin.ATTACHMENTS_ENV_VAR: 'db'}):
            self.policy.cb_apply()
        self.assertEqual(params.get_param(param), 'db')

    # ------------------------------------------------------------------
    # fail-safe behaviour
    # ------------------------------------------------------------------
    def test_missing_technical_administrator_hides_nothing(self):
        """No technical administrator means no policy at all.

        The menus are only offered to ``group_tech_admin``; hiding them while
        that group is empty would hide them from everybody, and nobody could
        give them back from the interface.
        """
        with patch.object(cb_limited_admin, 'tech_admin_ids', lambda env: []):
            self.assertEqual(self.policy.cb_apply(), {})
        self.assertEqual(self.env.ref('base.menu_management').groups_id,
                         self.group_tech)

    def test_one_failing_step_does_not_stop_the_others(self):
        self.policy.cb_restore()        # back to stock Odoo
        with patch.object(cb_limited_admin.CbLimitedAdmin, '_cb_step_menus',
                          side_effect=ValueError('boom')):
            changes = self.policy.cb_apply()
        self.assertNotIn('menus', changes)
        # another step still ran: the create/unlink bits were removed again
        self.assertIn('res_users_access', changes)
        self.assertEqual(self.env.ref('base.menu_management').groups_id,
                         self.group_system)

    def test_environment_kill_switch_restores_the_records(self):
        with patch.dict(os.environ, {cb_limited_admin.POLICY_ENV_VAR: '0'}):
            changes = self.policy.cb_apply()
            self.assertIn('apps_menu', changes)
            self.assertEqual(self.env.ref('base.menu_management').groups_id,
                             self.group_system)
            self.assertTrue(
                self.env.ref('base.access_res_users_group_erp_manager').perm_create)
            # idempotent: nothing left to restore
            self.assertEqual(self.policy.cb_apply(), {})

    def test_parameter_kill_switch_restores_the_records(self):
        self.env['ir.config_parameter'].sudo().set_param(
            cb_limited_admin.POLICY_PARAM, '0')
        changes = self.policy.cb_apply()
        self.assertIn('apps_menu', changes)
        self.assertEqual(self.env.ref('base.menu_management').groups_id,
                         self.group_system)

    def test_uninstall_restores_the_base_values(self):
        from ..hooks import restore_original_records
        changes = restore_original_records(self.env)
        self.assertIn('apps_menu', changes)
        self.assertIn('technical_menu', changes)
        self.assertEqual(self.env.ref('base.menu_custom').groups_id,
                         self.env.ref('base.group_no_one'))
        self.assertTrue(
            self.env.ref('base.access_res_users_group_erp_manager').perm_unlink)

    # ------------------------------------------------------------------
    # website
    # ------------------------------------------------------------------
    def test_settings_no_longer_implies_website_designer(self):
        if 'website' not in self.env or not self.env.ref(
                'website.group_website_designer', raise_if_not_found=False):
            self.skipTest("website is not installed in this database")
        designer = self.env.ref('website.group_website_designer')
        self.assertNotIn(
            designer, self.group_system.implied_ids,
            "Settings must not hand out website design rights any more")
        self.assertIn(
            designer, self.group_tech.implied_ids,
            "the technical administrator must keep the Website app")

    def test_limited_administrator_cannot_write_the_website(self):
        if 'website' not in self.env:
            self.skipTest("website is not installed in this database")
        self.assertFalse(
            self.env['website'].with_user(self.limited)
            .check_access_rights('write', raise_exception=False))

    def test_website_menu_is_technical_administrator_only(self):
        if 'website' not in self.env:
            self.skipTest("website is not installed in this database")
        menu = self.env.ref('website.menu_website_configuration')
        self.assertEqual(menu.groups_id, self.group_tech)

    # ------------------------------------------------------------------
    # the two mistakes that only the deploy log could reveal
    # ------------------------------------------------------------------
    def test_no_group_field_is_read_as_complete_name(self):
        """Static guard: ``mapped('complete_name')`` must not come back.

        ``res.groups`` has ``full_name``; ``complete_name`` belongs to
        ``ir.ui.menu``. Calling ``mapped('complete_name')`` on groups raises
        ``KeyError`` at runtime — in a data-file step that is caught and
        logged as "step failed", which is how it survived a release.
        Legitimate reads on menus are direct attributes (``menu.complete_name``)
        and are not what this test looks for.
        """
        module_root = os.path.dirname(os.path.dirname(
            os.path.abspath(cb_limited_admin.__file__)))
        offenders = []
        for folder, _dirs, files in os.walk(module_root):
            if '__pycache__' in folder:
                continue
            for name in files:
                if not name.endswith('.py'):
                    continue
                path = os.path.join(folder, name)
                with open(path, encoding='utf-8') as handle:
                    tree = ast.parse(handle.read(), filename=path)
                for node in ast.walk(tree):
                    if not isinstance(node, ast.Call):
                        continue
                    func = node.func
                    if not isinstance(func, ast.Attribute) or func.attr != 'mapped':
                        continue
                    if node.args and isinstance(node.args[0], ast.Constant) \
                            and node.args[0].value == 'complete_name':
                        offenders.append('%s:%s' % (
                            os.path.relpath(path, module_root), node.lineno))
        self.assertEqual(
            offenders, [],
            "res.groups spells it `full_name`; `complete_name` is a menu field")

    def test_the_deploy_helpers_can_import_odoo(self):
        """Both helpers died with ModuleNotFoundError on every boot.

        They live in ``deploy/`` next to the ``odoo`` package's *parent*, and
        Python only adds the script's own directory to ``sys.path`` — so
        ``import odoo`` failed and the filestore repair and the asset check
        never ran. Each script now bootstraps ``sys.path`` itself, and the
        entrypoint exports ``PYTHONPATH=/opt/odoo``.
        """
        repository = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(cb_limited_admin.__file__)))))
        deploy_path = os.path.join(repository, 'deploy')
        entrypoint = os.path.join(deploy_path, 'entrypoint.sh')
        if not os.path.isdir(deploy_path):
            self.skipTest("the deploy/ folder is not part of this checkout")
        for name in ('filestore_check.py', 'asset_check.py'):
            path = os.path.join(deploy_path, name)
            self.assertTrue(os.path.isfile(path), path)
            with open(path, encoding='utf-8') as handle:
                source = handle.read()
            self.assertIn('sys.path.insert', source,
                          "deploy/%s must bootstrap sys.path itself" % name)
        self.assertTrue(os.path.isfile(entrypoint), entrypoint)
        with open(entrypoint, encoding='utf-8') as handle:
            script = handle.read()
        self.assertIn('PYTHONPATH="/opt/odoo', script,
                      "the entrypoint must export PYTHONPATH for the helpers")
        for name in ('filestore_check.py', 'asset_check.py'):
            self.assertIn(name, script)

    # ------------------------------------------------------------------
    # the Customer Account field, whatever module computed it
    # ------------------------------------------------------------------
    def _customer_account_field(self):
        field = self.env['res.config.settings']._fields.get(
            'auth_signup_uninvited')
        if field is None:
            self.skipTest("auth_signup is not installed")
        return field

    def test_customer_account_default_is_filled_even_when_computed(self):
        """`website` computes the field, so `default_get` cannot read a parameter.

        That is the production case: `auth_signup_uninvited` is required (three
        copies in the Settings arch: auth_signup, sale, website) and its value is
        computed, so the record the client builds had *no* value at all and every
        save was refused with "Invalid fields: Customer Account".
        """
        self._customer_account_field()
        values = self.env['res.config.settings'].default_get(
            ['auth_signup_uninvited'])
        self.assertIn(values.get('auth_signup_uninvited'), ('b2b', 'b2c'))

    def test_customer_account_survives_onchange(self):
        """The record the client keeps after an edit must carry the value too."""
        self._customer_account_field()
        settings = self.env['res.config.settings']
        values = settings.default_get(['auth_signup_uninvited'])
        result = settings.onchange(
            values, [], {'auth_signup_uninvited': {}})
        self.assertIn((result.get('value') or {}).get('auth_signup_uninvited'),
                      ('b2b', 'b2c'))

    def test_customer_account_is_repaired_on_create(self):
        """Last line of defence: a client that sends the field empty."""
        self._customer_account_field()
        settings = self.env['res.config.settings'].create(
            {'auth_signup_uninvited': False})
        self.assertIn(settings.auth_signup_uninvited, ('b2b', 'b2c'))

    def test_settings_view_no_longer_hides_anything(self):
        """The whole Settings page is open to a Settings administrator again.

        Only the four power switches stay closed (Apps, Technical, Website
        theme, user creation), and they are closed by access rights and menu
        groups — not by hiding a box that would then silently drop whatever the
        user typed in it.

        The record itself must stay: its xml id is in every deployed database,
        and Odoo keeps the *old* arch of a record that disappears from a data
        file — which would leave the two boxes hidden for ever.
        """
        view = self.env.ref(
            'cb_dev_guard.view_general_configuration_limited_admin',
            raise_if_not_found=False)
        self.assertTrue(
            view, "the record is what rewrites the stale arch on upgrade")
        self.assertEqual(
            view.arch_db.strip(), '<data/>',
            "any spec left here would hide a block of the Settings page")

    # ------------------------------------------------------------------
    # the report stylesheet the bundle cannot compile without
    # ------------------------------------------------------------------
    def _report_style_attachment(self):
        return self.env['ir.attachment'].sudo().search([
            ('url', '=', cb_limited_admin.REPORT_STYLE_ASSET_URL),
        ])

    def test_report_style_is_restored_when_the_row_is_gone(self):
        """Deleting the row broke the report bundle for good.

        ``web.report_assets_common`` lists a stylesheet that only exists as an
        attachment, and ``res.company._update_asset_style`` starts with
        ``env.ref('web.asset_styles_company_report')``: once the row *and* its
        xml id are gone, nothing ever recreates them and every report prints the
        "A css error occured" fallback of ``Bundle.css``.
        """
        attachment = self._report_style_attachment()
        if not attachment:
            self.skipTest("web.asset_styles_company_report is not in this db")
        xmlid = self.env.ref(cb_limited_admin.REPORT_STYLE_ASSET_XMLID,
                             raise_if_not_found=False)
        attachment.unlink()
        if xmlid:
            xmlid.unlink()

        changes = self.policy.cb_apply()
        self.assertEqual(changes.get('report_style'), 'recreated')

        restored = self._report_style_attachment()
        self.assertTrue(restored, "the stylesheet must be back")
        self.assertTrue(restored.datas, "with content, not only a row")
        self.assertEqual(
            self.env.ref(cb_limited_admin.REPORT_STYLE_ASSET_XMLID,
                         raise_if_not_found=False).res_id,
            restored.id,
            "res.company._update_asset_style looks the attachment up by xml id")

    def test_report_style_is_rewritten_when_its_bytes_are_unreadable(self):
        attachment = self._report_style_attachment()
        if not attachment:
            self.skipTest("web.asset_styles_company_report is not in this db")
        attachment.write({'datas': b'not the company stylesheet'})
        changes = self.policy.cb_apply()
        self.assertEqual(changes.get('report_style'), 'rewritten')
        expected = self.env['res.company'].sudo()._get_asset_style_b64()
        self.assertEqual(self._report_style_attachment().datas, expected)

    def test_report_style_is_left_alone_when_correct(self):
        attachment = self._report_style_attachment()
        if not attachment:
            self.skipTest("web.asset_styles_company_report is not in this db")
        self.policy.cb_apply()
        changes = self.policy.cb_apply()
        self.assertNotIn('report_style', changes)

    def test_filestore_repair_never_deletes_an_asset_source(self):
        """Static guard on `deploy/filestore_check.py`.

        The stylesheet lives in an attachment whose URL is neither
        ``/web/assets/`` nor ``/web/content``; the repair used to classify it as
        an upload and delete it, which is one of the two ways the red CSS banner
        appeared. The helper must keep such rows.
        """
        module_root = os.path.dirname(os.path.dirname(
            os.path.abspath(cb_limited_admin.__file__)))
        repository = os.path.dirname(os.path.dirname(module_root))
        path = os.path.join(repository, 'deploy', 'filestore_check.py')
        if not os.path.isfile(path):
            self.skipTest("the deploy/ folder is not part of this checkout")
        with open(path, encoding='utf-8') as handle:
            source = handle.read()
        self.assertIn('def is_asset_source(', source)
        self.assertIn('sources = [r for r in missing', source)
        self.assertIn('source_ids', source,
                      "asset sources must be excluded from `to_delete`")

    # ------------------------------------------------------------------
    # the .po files Odoo reads when a language is installed
    # ------------------------------------------------------------------
    def test_translation_files_can_be_loaded(self):
        """`Add Languages` aborted with ``int('')`` on an Arabic .po file.

        Odoo's ``PoFileReader.__iter__`` (``odoo/tools/translate.py``) turns a
        ``code:`` reference into ``int(line_number)``, the line number being what
        polib parsed after the last colon of the reference. Two of our own files
        had

            #: code:addons/cb_analytics/static/src/xml/dashboard.xml

        i.e. no ``:0`` — the suffix Odoo's own .po files always carry — so
        ``int('')`` raised and the whole language install died with a raw
        ``RPC_ERROR`` naming no module at all.

        Static guard on purpose: the crash happens while *reading the file*, so
        it is detectable without a database. ``deploy/check_translations.py``
        does the same over every module, and also checks the ``#. module:``
        comment Odoo calls ``match.groups()`` on.
        """
        module_root = os.path.dirname(os.path.dirname(
            os.path.abspath(cb_limited_admin.__file__)))
        custom_addons = os.path.dirname(module_root)
        problems = []
        checked = 0
        for folder, _dirs, files in os.walk(custom_addons):
            if os.path.basename(folder) != 'i18n':
                continue
            for name in sorted(files):
                if not name.endswith('.po'):
                    continue
                path = os.path.join(folder, name)
                checked += 1
                with open(path, encoding='utf-8') as handle:
                    for number, line in enumerate(handle, 1):
                        if not line.startswith('#:'):
                            continue
                        for reference in line[2:].split():
                            if not reference.startswith('code:'):
                                continue
                            _head, separator, tail = reference.rpartition(':')
                            if not (separator and tail.isdigit()):
                                problems.append('%s:%s %s — needs %r' % (
                                    os.path.relpath(path, custom_addons),
                                    number, reference, reference + ':0'))
        if not checked:
            self.skipTest("no .po file in this checkout")
        self.assertEqual(
            problems, [],
            'Odoo does int(line_number) on a code occurrence: a reference '
            'without ":0" aborts "Add Languages" for the whole database')

    def test_layouts_never_interpolate_in_a_python_attribute(self):
        """`t-att-style` takes an expression, `t-attf-style` interpolates.

        17.0.1.2.0 wrote ``t-att-style="border-left: 5px solid {{ … }};"`` and
        QWeb compiled the CSS as Python: the document layout preview (and every
        report using that layout) failed with ``SyntaxError: invalid decimal
        literal``. Same defect class as the Settings xpath: the mistake is in the
        file, so a static check is enough to catch it.
        """
        module_root = os.path.dirname(os.path.dirname(
            os.path.abspath(cb_limited_admin.__file__)))
        custom_addons = os.path.dirname(module_root)
        offenders = []
        checked = 0
        for folder, _dirs, files in os.walk(custom_addons):
            for name in sorted(files):
                if not name.endswith('.xml'):
                    continue
                path = os.path.join(folder, name)
                with open(path, encoding='utf-8') as handle:
                    source = _xml_without_comments(handle.read())
                checked += 1
                for match in re.finditer(r't-att-(?!f-)([a-z-]+)="([^"]*)"', source):
                    if '{{' in match.group(2) or '#{' in match.group(2):
                        offenders.append('%s: t-att-%s="%s"' % (
                            os.path.relpath(path, custom_addons),
                            match.group(1), match.group(2)[:60]))
        if not checked:
            self.skipTest("no xml file in this checkout")
        self.assertEqual(
            offenders, [],
            'interpolation belongs to t-attf-*, otherwise QWeb compiles the '
            'value as Python and the template cannot be rendered')

    def test_field_widgets_are_never_on_a_table_element(self):
        """`t-field` on a `<td>` aborts the template at compile time.

        17.0.1.2.1 shipped the Compact footer as

            <td class="cb_footer_text" t-field="company.report_footer"/>

        and Odoo's ``ir_qweb._compile_directive_field`` raised

            AssertionError: QWeb widgets do not work correctly on 'td' elements
            Template: careerbook_theme.external_layout_cb_compact

        so *Configure your document layout* and every invoice PDF using that
        layout died. A widget renders markup inside the node, and the parser
        will not accept ``td > td``; the value has to come one node deeper:

            <td class="cb_footer_text"><span t-field="company.report_footer"/></td>

        The forbidden tags are the ones Odoo asserts on. Static check: the
        failure happens while the template is compiled, before any record is
        read. ``deploy/check_report_views.py`` keeps the same list.
        """
        forbidden = ('table', 'tbody', 'thead', 'tfoot', 'tr', 'td',
                     'li', 'ul', 'ol', 'dl', 'dt', 'dd')
        module_root = os.path.dirname(os.path.dirname(
            os.path.abspath(cb_limited_admin.__file__)))
        custom_addons = os.path.dirname(module_root)
        pattern = re.compile(
            r'<(%s)\b([^>]*)>' % '|'.join(forbidden), re.IGNORECASE)
        offenders = []
        checked = 0
        for folder, _dirs, files in os.walk(custom_addons):
            for name in sorted(files):
                if not name.endswith('.xml'):
                    continue
                path = os.path.join(folder, name)
                with open(path, encoding='utf-8') as handle:
                    source = _xml_without_comments(handle.read())
                checked += 1
                for match in pattern.finditer(source):
                    if 't-field=' not in match.group(2):
                        continue
                    offenders.append('<%s …> in %s' % (
                        match.group(1),
                        os.path.relpath(path, custom_addons)))
        if not checked:
            self.skipTest("no xml file in this checkout")
        self.assertEqual(
            offenders, [],
            'QWeb widgets cannot render on a table or list element: the '
            'template fails to compile and takes the whole report with it')


@tagged('post_install', '-at_install')
class TestOpenPolicy(TransactionCase):
    """The default policy: administrators are administrators.

    What stays closed is what the module exists for — the Apps menu, the
    Technical menus, developer mode, and creating/deleting users. Everything
    else used to be taken away (website groups, group management, record
    rules, module operations behind the Settings page), and that turned a
    plain "Apply" on Settings → Sales into::

        Access Error: CareerBook developer gate — Developer mode and app
        management are locked, and only the technical administrator can
        unlock them.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group_tech = cls.env.ref('cb_dev_guard.group_tech_admin')
        cls.tech_admin = new_test_user(
            cls.env, login=TECH_LOGIN, groups='base.group_system',
            name='Technical Administrator')
        cls.limited = new_test_user(
            cls.env, login='open.admin@example.com',
            groups='base.group_system,base.group_erp_manager',
            name='Open Administrator')
        cls.policy = cls.env['cb.limited.admin']
        cls.env['ir.config_parameter'].sudo().set_param(
            cb_tech_admin.ACCESS_POLICY_PARAM,
            cb_tech_admin.ACCESS_POLICY_OPEN)

    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param(
            cb_tech_admin.ACCESS_POLICY_PARAM,
            cb_tech_admin.ACCESS_POLICY_OPEN)
        self.policy.cb_apply()

    def _as_web_request(self):
        return patch.object(cb_tech_admin, 'request', object())

    def _fake_request(self, uid):
        return SimpleNamespace(
            env=SimpleNamespace(uid=uid),
            session={'cb_dev_unlock_until': 0},
        )

    # ------------------------------------------------------------------
    def test_open_is_the_default(self):
        self.env['ir.config_parameter'].sudo().search(
            [('key', '=', cb_tech_admin.ACCESS_POLICY_PARAM)]).unlink()
        self.assertEqual(cb_tech_admin.access_policy(self.env), 'open')

    def test_permissions_are_not_stripped(self):
        no_one = self.env.ref('base.group_no_one')
        self.limited.write({'groups_id': [Command.link(no_one.id)]})
        self.policy.cb_apply()
        self.assertIn(
            no_one, self.limited.groups_id,
            "the open policy must not take a group away from the administrator")

    def test_apps_menu_stays_hidden(self):
        self.policy.cb_apply()
        self.assertEqual(self.env.ref('base.menu_management').groups_id,
                         self.group_tech)
        self.assertEqual(self.env.ref('base.menu_custom').groups_id,
                         self.group_tech)

    def test_module_operations_pass_so_settings_can_be_saved(self):
        """The Settings page installs modules on Apply: it must not be gated."""
        module = self.env['ir.module.module'].sudo().search([], limit=1)
        fake_request = self._fake_request(self.limited.id)
        with patch.object(module_guard, 'request', fake_request), \
                patch.object(guard_http, 'request', fake_request):
            self.assertTrue(module.write({}))

    def test_uninstalling_stays_in_the_technical_administrators_hands(self):
        module = self.env['ir.module.module'].sudo().search([], limit=1)
        fake_request = self._fake_request(self.limited.id)
        with patch.object(module_guard, 'request', fake_request), \
                patch.object(guard_http, 'request', fake_request), \
                self.assertRaises(AccessError):
            module.button_uninstall()

    def test_security_configuration_is_open(self):
        """Record rules and access rights are part of "all the permissions"."""
        rule = self.env['ir.rule'].sudo().search([], limit=1)
        with patch.object(cb_tech_admin, 'request', object()), \
                patch.object(security_guard, 'request', object()):
            self.assertTrue(self.env['ir.rule'].with_user(self.limited).browse(
                rule.id).write({}))

    def test_groups_can_be_managed(self):
        group = self.env['res.groups'].sudo().search(
            [('name', '=', 'Report Readers')], limit=1)
        if not group:
            group = self.env['res.groups'].sudo().create(
                {'name': 'Report Readers'})
        with self._as_web_request():
            self.env['res.groups'].with_user(self.limited).browse(
                group.id).write({'name': 'Report Readers (open)'})

    def test_users_still_cannot_be_created_or_deleted(self):
        self.assertFalse(
            self.env['res.users'].with_user(self.limited)
            .check_access_rights('create', raise_exception=False))
        self.assertFalse(
            self.env['res.users'].with_user(self.limited)
            .check_access_rights('unlink', raise_exception=False))

    def test_technical_administrator_account_stays_protected(self):
        with self._as_web_request(), self.assertRaises(AccessError):
            self.env['res.users'].with_user(self.limited).browse(
                self.tech_admin.id).write({'password': 'takeover'})
