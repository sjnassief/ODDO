# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCbCheque(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.context_today(cls.env['cb.cheque'])
        cls.partner = cls.env['res.partner'].create({
            'name': 'مصنع النور للمعدات',
            'supplier_rank': 1,
        })
        cls.customer = cls.env['res.partner'].create({
            'name': 'ورشة السلام',
            'customer_rank': 1,
        })
        cls.journal = cls.env['account.journal'].search(
            [('type', '=', 'bank'), ('company_id', '=', cls.env.company.id)], limit=1)
        if not cls.journal:
            cls.journal = cls.env['account.journal'].create({
                'name': 'Bank (test)',
                'type': 'bank',
                'code': 'CBTST',
                'company_id': cls.env.company.id,
            })

    # ------------------------------------------------------------------ helpers
    def _cheque(self, **values):
        base = {
            'name': '123456',
            'direction': 'out',
            'partner_id': self.partner.id,
            'amount': 15000.0,
            'issue_date': self.today,
            'due_date': self.today + timedelta(days=60),
            'journal_id': self.journal.id,
        }
        base.update(values)
        return self.env['cb.cheque'].create(base)

    # -------------------------------------------------------------------- tests
    def test_01_defaults(self):
        cheque = self._cheque()
        self.assertEqual(cheque.state, 'draft')
        self.assertEqual(cheque.partner_type, 'supplier')
        self.assertEqual(cheque.days_to_due, 60)
        self.assertEqual(cheque.company_id, self.env.company)

    def test_02_partner_type_follows_direction(self):
        cheque = self._cheque(direction='in', partner_id=self.customer.id)
        self.assertEqual(cheque.partner_type, 'customer')

    def test_03_dates_constraint(self):
        with self.assertRaises(ValidationError):
            self._cheque(due_date=self.today - timedelta(days=1))

    def test_04_amount_must_be_positive(self):
        with self.assertRaises(ValidationError):
            self._cheque(amount=0.0)

    def test_05_full_life_cycle_outgoing(self):
        cheque = self._cheque()
        cheque.action_register()
        self.assertEqual(cheque.state, 'registered')

        cheque.action_collect()
        self.assertEqual(cheque.state, 'collected')
        self.assertTrue(cheque.payment_id, 'A payment must be created on collect')
        self.assertEqual(cheque.payment_id.amount, 15000.0)
        self.assertEqual(cheque.payment_id.payment_type, 'outbound')
        self.assertEqual(cheque.payment_id.partner_type, 'supplier')
        self.assertEqual(cheque.payment_id.journal_id, self.journal)
        self.assertEqual(cheque.payment_id.state, 'posted')

    def test_06_return_cancels_the_payment(self):
        cheque = self._cheque()
        cheque.action_register()
        cheque.action_collect()
        payment = cheque.payment_id
        cheque.write({'return_reason': 'الرصيد غير كافٍ'})
        cheque.action_return()
        self.assertEqual(cheque.state, 'returned')
        self.assertEqual(payment.state, 'cancel')
        # the register keeps the cheque: it can be registered again
        cheque.action_register()
        self.assertEqual(cheque.state, 'registered')

    def test_07_collected_cheque_cannot_be_cancelled(self):
        cheque = self._cheque()
        cheque.action_register()
        cheque.action_collect()
        with self.assertRaises(UserError):
            cheque.action_cancel()

    def test_08_only_incoming_is_deposited(self):
        outgoing = self._cheque()
        outgoing.action_register()
        with self.assertRaises(UserError):
            outgoing.action_deposit()

        incoming = self._cheque(direction='in', partner_id=self.customer.id,
                                name='778899')
        incoming.action_register()
        incoming.action_deposit()
        self.assertEqual(incoming.state, 'deposited')

    def test_09_due_state_and_filter(self):
        soon = self._cheque(name='SOON', due_date=self.today + timedelta(days=3))
        far = self._cheque(name='FAR', due_date=self.today + timedelta(days=120))
        overdue = self._cheque(
            name='LATE', issue_date=self.today - timedelta(days=40),
            due_date=self.today - timedelta(days=2))

        self.assertEqual(soon.due_state, 'due_7')
        self.assertEqual(far.due_state, 'not_due')
        self.assertEqual(overdue.due_state, 'overdue')
        self.assertEqual(overdue.days_to_due, -2)

        Cheque = self.env['cb.cheque']
        found = Cheque.search([('due_state', '=', 'due_7')])
        self.assertIn(soon, found)
        self.assertNotIn(far, found)

        late = Cheque.search([('due_state', '=', 'overdue')])
        self.assertIn(overdue, late)

        closed = Cheque.search([('due_state', '=', 'closed')])
        self.assertFalse(closed, 'Nothing is collected yet')

    def test_10_collected_is_closed_not_overdue(self):
        cheque = self._cheque(issue_date=self.today - timedelta(days=60),
                             due_date=self.today - timedelta(days=5))
        cheque.action_register()
        cheque.action_collect()
        self.assertEqual(cheque.due_state, 'closed')

    def test_11_payment_reference_carries_the_cheque_number(self):
        cheque = self._cheque(name='998877')
        cheque.action_register()
        cheque.action_collect()
        self.assertIn('998877', cheque.payment_id.payment_reference or '')
