# -*- coding: utf-8 -*-
"""The expense flow end to end, as one of the two leaders.

The group is what Odoo calls "Administrator" for expenses, but approving is
only half of it: posting the entry needs Billing, and Billing is read/write on
every journal entry in the company. These tests pin down that the whole flow
works *and* that the elevation used to make it work did not open the books.
"""

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestExpenseFlow(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['res.lang']._activate_lang('en_US')
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        cls.leader = Users.create({
            'name': 'Expense Leader',
            'login': 'cb.flow.leader@example.com',
            'groups_id': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('cb_user_limits.group_user_creator').id,
            ])],
        })
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Expense Leader',
            'user_id': cls.leader.id,
            'work_email': 'cb.flow.leader@example.com',
        })

    def _sheet(self):
        env = self.env(user=self.leader)
        expense = env['hr.expense'].create({
            'name': 'Taxi',
            'employee_id': self.employee.id,
            'total_amount_currency': 175.0,
        })
        return env['hr.expense.sheet'].create({
            'name': 'TEST/EXPENSE/1',
            'employee_id': self.employee.id,
            'expense_line_ids': [(4, expense.id)],
        })

    # ------------------------------------------------------------------ tests
    def test_the_whole_flow_runs_for_a_leader(self):
        """Create, submit, approve, post - without Billing."""
        sheet = self._sheet()
        sheet.action_submit_sheet()
        self.assertEqual(sheet.state, 'submit')
        sheet.action_approve_expense_sheets()
        self.assertEqual(sheet.state, 'approve')
        sheet.action_sheet_move_create()
        self.assertEqual(sheet.state, 'post', 'the sheet must reach "posted"')
        self.assertEqual(len(sheet.account_move_ids), 1,
                         'posting must produce exactly one journal entry')

    def test_a_leader_cannot_write_journal_entries_by_hand(self):
        """The elevation is one button, not an accounting licence.

        Without Billing a leader must still be refused when creating a move
        directly: the override above only covers Odoo's own post button.
        """
        env = self.env(user=self.leader)
        with self.assertRaises(AccessError):
            env['account.move'].create({
                'move_type': 'entry',
                'line_ids': [(0, 0, {
                    'name': 'hand written',
                    'account_id': self.env['account.account'].search(
                        [('company_id', '=', self.env.company.id)], limit=1).id,
                    'debit': 10.0,
                })],
            })

    def test_a_leader_can_open_and_edit_employees(self):
        """What was asked for first: the employee list, and not read-only."""
        env = self.env(user=self.leader)
        employees = env['hr.employee'].search([])
        self.assertIn(self.employee, employees)
        env['hr.employee'].browse(self.employee.id).write({'job_title': 'Site lead'})
        self.assertEqual(self.employee.job_title, 'Site lead')
        self.assertTrue(env['hr.employee'].create({'name': 'New Hire'}).id)
