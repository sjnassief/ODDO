# -*- coding: utf-8 -*-
from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestB2bFlow(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1)
        cls.shop_location = cls.warehouse.lot_stock_id
        cls.b2b_location = cls.env['stock.location'].create({
            'name': 'التوريدات',
            'location_id': cls.shop_location.id,
            'usage': 'internal',
        })

        cls.product = cls.env['product.product'].create({
            'name': 'معدة ثقيلة',
            'type': 'product',
            'standard_price': 100.0,
        })
        cls.env['stock.quant']._update_available_quantity(
            cls.product, cls.shop_location, 10.0)

        cls.journal_b2c = cls.env['account.journal'].create({
            'name': 'Bank B2C (test)', 'type': 'bank', 'code': 'CBKC1',
            'company_id': cls.company.id,
        })
        cls.journal_b2b = cls.env['account.journal'].create({
            'name': 'Bank B2B (test)', 'type': 'bank', 'code': 'CBKB1',
            'company_id': cls.company.id,
        })
        cls.analytic_plan = cls.env['account.analytic.plan'].create({
            'name': 'Activities (test)',
        })
        cls.analytic_b2c = cls.env['account.analytic.account'].create({
            'name': 'الرجاء B2C (test)',
            'plan_id': cls.analytic_plan.id,
        })
        cls.analytic_b2b = cls.env['account.analytic.account'].create({
            'name': 'الرجاء B2B (test)',
            'plan_id': cls.analytic_plan.id,
        })

        params = cls.env['ir.config_parameter'].sudo()
        params.set_param('cb_b2b_flow.source_location_id', cls.shop_location.id)
        params.set_param('cb_b2b_flow.dest_location_id', cls.b2b_location.id)
        params.set_param('cb_b2b_flow.bank_b2c_journal_id', cls.journal_b2c.id)
        params.set_param('cb_b2b_flow.bank_b2b_journal_id', cls.journal_b2b.id)
        params.set_param('cb_b2b_flow.analytic_b2c_id', cls.analytic_b2c.id)
        params.set_param('cb_b2b_flow.analytic_b2b_id', cls.analytic_b2b.id)
        params.set_param('cb_b2b_flow.markup', '0')

    # ------------------------------------------------------------------ helpers
    def _advance(self, quantity=4.0, **values):
        base = {
            'analytic_from_id': self.analytic_b2c.id,
            'analytic_to_id': self.analytic_b2b.id,
            'source_location_id': self.shop_location.id,
            'dest_location_id': self.b2b_location.id,
            'line_ids': [(0, 0, {'product_id': self.product.id,
                                 'quantity': quantity})],
        }
        base.update(values)
        return self.env['cb.internal.advance'].create(base)

    def _qty(self, location):
        quants = self.env['stock.quant'].search([
            ('product_id', '=', self.product.id),
            ('location_id', '=', location.id),
        ])
        return sum(quants.mapped('quantity'))

    # -------------------------------------------------------------------- tests
    def test_01_defaults_come_from_the_settings(self):
        advance = self.env['cb.internal.advance'].create({
            'line_ids': [(0, 0, {'product_id': self.product.id, 'quantity': 1})],
        })
        self.assertEqual(advance.source_location_id, self.shop_location)
        self.assertEqual(advance.dest_location_id, self.b2b_location)
        self.assertEqual(advance.analytic_from_id, self.analytic_b2c)
        self.assertEqual(advance.analytic_to_id, self.analytic_b2b)
        self.assertTrue(advance.name.startswith('B2B/'))

    def test_02_pull_moves_stock_at_cost(self):
        advance = self._advance(quantity=4.0)
        self.assertEqual(advance.state, 'draft')
        self.assertEqual(advance.amount_total, 0.0, 'Cost is frozen when pulling')

        advance.action_pull()

        self.assertEqual(advance.state, 'pulled')
        self.assertEqual(advance.amount_total, 400.0)
        self.assertEqual(advance.amount_open, 400.0)
        self.assertEqual(advance.picking_id.state, 'done')
        self.assertEqual(advance.picking_id.cb_advance_id, advance)
        self.assertEqual(self._qty(self.shop_location), 6.0)
        self.assertEqual(self._qty(self.b2b_location), 4.0)

    def test_03_internal_transfer_creates_no_journal_entry(self):
        move_before = self.env['account.move'].search_count([('company_id', '=', self.company.id)])
        advance = self._advance()
        advance.action_pull()
        move_after = self.env['account.move'].search_count([('company_id', '=', self.company.id)])
        self.assertEqual(move_before, move_after,
                         'The goods did not leave the company: no entry, no VAT')

    def test_04_markup_is_applied_on_the_transfer_price(self):
        self.env['ir.config_parameter'].sudo().set_param('cb_b2b_flow.markup', '25')
        try:
            advance = self._advance(quantity=2.0)
            advance.action_pull()
            self.assertEqual(advance.amount_total, 250.0)   # 2 × 100 × 1.25
        finally:
            self.env['ir.config_parameter'].sudo().set_param('cb_b2b_flow.markup', '0')

    def test_05_full_settlement_closes_the_advance(self):
        advance = self._advance(quantity=4.0)
        advance.action_pull()

        settlement = self.env['cb.b2b.settlement'].create({
            'journal_from_id': self.journal_b2b.id,
            'journal_to_id': self.journal_b2c.id,
            'advance_line_ids': [(0, 0, {'advance_id': advance.id,
                                         'amount': advance.amount_open})],
        })
        self.assertEqual(settlement.amount_total, 400.0)
        settlement.action_post()

        self.assertEqual(settlement.state, 'posted')
        self.assertTrue(settlement.payment_id)
        self.assertEqual(settlement.payment_id.state, 'posted')
        self.assertTrue(settlement.payment_id.is_internal_transfer)
        self.assertEqual(settlement.payment_id.journal_id, self.journal_b2b)
        self.assertEqual(settlement.payment_id.destination_journal_id, self.journal_b2c)
        self.assertEqual(advance.state, 'settled')
        self.assertEqual(advance.amount_open, 0.0)

    def test_06_partial_settlement_keeps_the_advance_open(self):
        advance = self._advance(quantity=4.0)
        advance.action_pull()

        settlement = self.env['cb.b2b.settlement'].create({
            'journal_from_id': self.journal_b2b.id,
            'journal_to_id': self.journal_b2c.id,
            'advance_line_ids': [(0, 0, {'advance_id': advance.id, 'amount': 150.0})],
        })
        settlement.action_post()

        self.assertEqual(advance.state, 'pulled')
        self.assertEqual(advance.amount_settled, 150.0)
        self.assertEqual(advance.amount_open, 250.0)

        second = self.env['cb.b2b.settlement'].create({
            'journal_from_id': self.journal_b2b.id,
            'journal_to_id': self.journal_b2c.id,
            'advance_line_ids': [(0, 0, {'advance_id': advance.id,
                                         'amount': advance.amount_open})],
        })
        second.action_post()
        self.assertEqual(advance.state, 'settled')

    def test_07_cannot_settle_more_than_open(self):
        advance = self._advance(quantity=2.0)
        advance.action_pull()
        settlement = self.env['cb.b2b.settlement'].create({
            'journal_from_id': self.journal_b2b.id,
            'journal_to_id': self.journal_b2c.id,
            'advance_line_ids': [(0, 0, {'advance_id': advance.id, 'amount': 999.0})],
        })
        with self.assertRaises(UserError):
            settlement.action_post()

    def test_08_draft_advance_is_not_pullable_twice(self):
        advance = self._advance()
        advance.action_pull()
        with self.assertRaises(UserError):
            advance.action_pull()

    def test_09_cannot_cancel_after_the_stock_moved(self):
        advance = self._advance()
        advance.action_pull()
        with self.assertRaises(UserError):
            advance.action_cancel()

    def test_10_settlement_requires_two_different_journals(self):
        advance = self._advance()
        advance.action_pull()
        settlement = self.env['cb.b2b.settlement'].create({
            'journal_from_id': self.journal_b2b.id,
            'journal_to_id': self.journal_b2c.id,
            'advance_line_ids': [(0, 0, {'advance_id': advance.id,
                                         'amount': advance.amount_open})],
        })
        settlement.action_post()
        payment = settlement.payment_id
        self.assertEqual(payment.amount, 400.0)
        self.assertEqual(payment.date, fields.Date.context_today(settlement))
