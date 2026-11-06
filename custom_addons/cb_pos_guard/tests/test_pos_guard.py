# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPosGuard(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.journal = cls.env['account.journal'].search(
            [('type', '=', 'sale'), ('company_id', '=', cls.company.id)], limit=1)
        cls.cash_journal = cls.env['account.journal'].search(
            [('type', '=', 'cash'), ('company_id', '=', cls.company.id)], limit=1)
        # A cash payment method belongs to one POS only, so this test builds
        # its own journal and method instead of borrowing the shop's.
        cls.cash_journal = cls.env['account.journal'].create({
            'name': 'Guard cash (test)', 'type': 'cash', 'code': 'GDCSH',
            'company_id': cls.company.id,
        })
        cls.payment_method = cls.env['pos.payment.method'].create({
            'name': 'Cash guard (test)',
            'journal_id': cls.cash_journal.id,
        })
        cls.config = cls.env['pos.config'].create({
            'name': 'Guard test POS',
            'journal_id': cls.journal.id,
            'payment_method_ids': [(6, 0, cls.payment_method.ids)],
        })
        cls.product = cls.env['product.product'].create({
            'name': 'قطعة غيار',
            'type': 'consu',
            'standard_price': 100.0,
            'list_price': 150.0,
            'available_in_pos': True,
        })
        cls.params = cls.env['ir.config_parameter'].sudo()

    def setUp(self):
        super().setUp()
        self.params.set_param('cb_pos_guard.cash_tolerance', '0')
        self.params.set_param('cb_pos_guard.block_below_cost', 'True')
        self.params.set_param('cb_pos_guard.manager_bypass', 'True')

    def _open_session(self):
        session = self.env['pos.session'].create({
            'config_id': self.config.id,
            'user_id': self.env.uid,
        })
        session.action_pos_session_open()
        # With cash control on, the UI sets the counted opening cash before the
        # session is usable; do the same thing here.
        if session.state == 'opening_control':
            session.write({'state': 'opened'})
        self.assertEqual(session.state, 'opened')
        return session

    def _order(self, session, price, quantity=1.0, discount=0.0):
        return self.env['pos.order'].create({
            'session_id': session.id,
            'partner_id': False,
            'amount_tax': 0.0,
            'amount_total': price * quantity,
            'amount_paid': 0.0,
            'amount_return': 0.0,
            'lines': [(0, 0, {
                'product_id': self.product.id,
                'qty': quantity,
                'price_unit': price,
                'discount': discount,
                'price_subtotal': price * quantity,
                'price_subtotal_incl': price * quantity,
            })],
        })

    # ------------------------------------------------------------ cash drawer
    def test_01_cash_difference_blocks_the_closing(self):
        session = self._open_session()
        session.cash_register_balance_end_real = 300.0
        with self.assertRaises(UserError):
            session._validate_session()

    def test_02_tolerance_lets_the_closing_through(self):
        self.params.set_param('cb_pos_guard.cash_tolerance', '400')
        session = self._open_session()
        session.cash_register_balance_end_real = 300.0
        session._validate_session()
        self.assertEqual(session.state, 'closed')

    def test_03_negative_tolerance_disables_the_guard(self):
        self.params.set_param('cb_pos_guard.cash_tolerance', '-1')
        session = self._open_session()
        session.cash_register_balance_end_real = 5000.0
        session._validate_session()
        self.assertEqual(session.state, 'closed')

    def test_04_balanced_drawer_closes(self):
        session = self._open_session()
        session._validate_session()
        self.assertEqual(session.state, 'closed')

    # ---------------------------------------------------------- below cost
    def test_05_below_cost_is_blocked(self):
        self.params.set_param('cb_pos_guard.manager_bypass', 'False')
        session = self._open_session()
        with self.assertRaises(UserError):
            self._order(session, price=80.0)

    def test_06_at_or_above_cost_is_fine(self):
        self.params.set_param('cb_pos_guard.manager_bypass', 'False')
        session = self._open_session()
        order = self._order(session, price=100.0)
        self.assertTrue(order.lines)

    def test_07_a_manager_can_go_below_cost(self):
        self.params.set_param('cb_pos_guard.manager_bypass', 'True')
        session = self._open_session()
        # the admin user is a POS manager
        order = self._order(session, price=10.0)
        self.assertTrue(order.lines)

    def test_08_switch_off_the_guard(self):
        self.params.set_param('cb_pos_guard.block_below_cost', 'False')
        self.params.set_param('cb_pos_guard.manager_bypass', 'False')
        session = self._open_session()
        order = self._order(session, price=10.0)
        self.assertTrue(order.lines)

    def test_09_discount_is_taken_into_account(self):
        self.params.set_param('cb_pos_guard.manager_bypass', 'False')
        session = self._open_session()
        # 150 with 40% discount = 90 net, below the 100 cost
        with self.assertRaises(UserError):
            self._order(session, price=150.0, discount=40.0)

    def test_10_returns_are_not_blocked(self):
        self.params.set_param('cb_pos_guard.manager_bypass', 'False')
        session = self._open_session()
        order = self._order(session, price=50.0, quantity=-1.0)
        self.assertTrue(order.lines)
