# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAlrajaSetup(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env.company

    def _wizard(self):
        return self.env['cb.alraja.setup'].create({'company_id': self.company.id})

    # ------------------------------------------------------------------ helpers
    def _counts(self):
        return {
            'journal': self.env['account.journal'].search_count(
                [('company_id', '=', self.company.id)]),
            'analytic': self.env['account.analytic.account'].search_count([]),
            'pos': self.env['pos.config'].search_count(
                [('company_id', '=', self.company.id)]),
            'location': self.env['stock.location'].search_count([]),
        }

    # -------------------------------------------------------------------- tests
    def test_01_audit_writes_nothing(self):
        before = self._counts()
        wizard = self._wizard()
        wizard.action_audit()
        after = self._counts()

        self.assertEqual(before, after, 'The audit must not create anything')
        self.assertTrue(wizard.line_ids, 'The checklist must be filled')
        self.assertIn('missing', wizard.line_ids.mapped('status'))
        self.assertIn('manual', wizard.line_ids.mapped('status'))

    def test_02_apply_creates_the_configuration(self):
        wizard = self._wizard()
        wizard.action_apply()

        for code in ('CSHB2C', 'CSHB2B', 'BNKB2C', 'BNKB2B', 'SALB2B',
                     'CHQIN', 'CHQOUT'):
            self.assertTrue(
                self.env['account.journal'].search([
                    ('code', '=', code), ('company_id', '=', self.company.id)]),
                'Journal %s must exist after apply' % code)

        b2c = self.env['account.analytic.account'].search([('name', '=', 'الرجاء B2C')])
        b2b = self.env['account.analytic.account'].search([('name', '=', 'الرجاء B2B')])
        self.assertEqual(len(b2c), 1)
        self.assertEqual(len(b2b), 1)

        self.assertTrue(self.env['stock.location'].search([
            ('name', '=', 'التوريدات'), ('usage', '=', 'internal')]))
        self.assertTrue(self.env['pos.config'].search([
            ('company_id', '=', self.company.id)]))

        self.assertFalse(
            [line for line in wizard.line_ids if line.status in ('missing', 'warning')],
            'Nothing should be left missing after apply')

    def test_03_apply_is_idempotent(self):
        self._wizard().action_apply()
        journals = self.env['account.journal'].search_count(
            [('company_id', '=', self.company.id)])
        analytics = self.env['account.analytic.account'].search_count([])

        second = self._wizard()
        second.action_apply()

        self.assertNotIn('created', second.line_ids.mapped('status'),
                         'The second run must create nothing')
        self.assertEqual(
            journals,
            self.env['account.journal'].search_count([('company_id', '=', self.company.id)]))
        self.assertEqual(
            analytics, self.env['account.analytic.account'].search_count([]))

    def test_04_parameters_are_stored_for_the_b2b_flow(self):
        wizard = self._wizard()
        wizard.action_apply()
        params = self.env['ir.config_parameter'].sudo()

        b2c = self.env['account.analytic.account'].search([('name', '=', 'الرجاء B2C')])
        self.assertEqual(int(params.get_param('cb_b2b_flow.analytic_b2c_id')), b2c.id)
        self.assertEqual(params.get_param('cb_b2b_flow.mode'), 'one_company')
        self.assertEqual(params.get_param('cb_b2b_flow.markup'), '0')
        self.assertTrue(params.get_param('cb_b2b_flow.dest_location_id'))

    def test_05_sales_in_salb2b_get_the_b2b_analytic(self):
        self._wizard().action_apply()
        b2b = self.env['account.analytic.account'].search([('name', '=', 'الرجاء B2B')])
        salb2b = self.env['account.journal'].search([
            ('code', '=', 'SALB2B'), ('company_id', '=', self.company.id)], limit=1)
        self.assertTrue(salb2b, 'SALB2B must exist')

        partner = self.env['res.partner'].create({'name': 'مصنع الأسمنت', 'customer_rank': 1})
        product = self.env['product.product'].create({
            'name': 'معدة', 'type': 'product', 'standard_price': 100.0, 'list_price': 150.0,
        })
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': partner.id,
            'journal_id': salb2b.id,
            'invoice_date': '2026-01-15',
            'invoice_line_ids': [(0, 0, {
                'product_id': product.id,
                'quantity': 2,
                'price_unit': 150.0,
                'tax_ids': [(6, 0, [])],
            })],
        })
        line = invoice.invoice_line_ids
        self.assertEqual(
            line.analytic_distribution, {str(b2b.id): 100},
            'A line booked in SALB2B belongs to the B2B activity')

    def test_06_other_journals_are_not_touched(self):
        self._wizard().action_apply()
        partner = self.env['res.partner'].create({'name': 'عميل نقدي', 'customer_rank': 1})
        product = self.env['product.product'].create({
            'name': 'معدة ٢', 'type': 'product', 'list_price': 50.0,
        })
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': partner.id,
            'invoice_line_ids': [(0, 0, {
                'product_id': product.id,
                'quantity': 1,
                'price_unit': 50.0,
                'tax_ids': [(6, 0, [])],
            })],
        })
        self.assertFalse(
            invoice.invoice_line_ids.analytic_distribution,
            'A journal with no distribution model leaves the line alone')
