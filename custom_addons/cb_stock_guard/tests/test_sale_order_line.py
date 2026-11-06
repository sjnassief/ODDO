# -*- coding: utf-8 -*-
"""The sale line guard must not need ``sale_stock`` to exist.

``cb_stock_guard`` depends on ``stock`` + ``sale_management`` on purpose, and
``sale_stock`` is **not** in ``deploy/lean-addons.txt`` — so on a real
deployment there is no ``sale.order.warehouse_id``. Reading it directly made
every quotation line raise::

    AttributeError: 'sale.order' object has no attribute 'warehouse_id'

from the onchange (while typing) and from the constraint (when saving), i.e.
the whole Sales screen answered "Odoo Server Error". These tests keep the
fallback honest and run on a database **with and without** ``sale_stock``.
"""

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged

P_ENABLED = 'cb_stock_guard.enabled'
P_LEVEL = 'cb_stock_guard.level'
P_SALE = 'cb_stock_guard.check_sale'


@tagged('post_install', '-at_install')
class TestSaleOrderLineGuard(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env['ir.config_parameter'].sudo()
        params.set_param(P_ENABLED, '1')
        params.set_param(P_LEVEL, 'block')
        params.set_param(P_SALE, '1')
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1)
        cls.partner = cls.env['res.partner'].create({'name': 'Guard Customer'})
        cls.product = cls.env['product.product'].create({
            'name': 'Guarded Product',
            'type': 'product',
            'list_price': 100.0,
        })
        cls.env['stock.quant']._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 10.0)

    def _order(self, qty):
        return self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': qty,
            })],
        })

    # ------------------------------------------------------------------
    def test_a_quotation_line_can_be_created(self):
        """The regression: this raised AttributeError without ``sale_stock``."""
        order = self._order(2.0)
        self.assertEqual(len(order.order_line), 1)
        self.assertEqual(order.order_line.product_uom_qty, 2.0)

    def test_guard_location_falls_back_to_the_company_warehouse(self):
        line = self._order(1.0).order_line
        self.assertEqual(line._cb_guard_location(), self.warehouse.lot_stock_id)

    def test_guard_location_prefers_the_order_warehouse(self):
        """With ``sale_stock`` installed the order's own warehouse wins."""
        order = self._order(1.0)
        if 'warehouse_id' not in order._fields:
            self.skipTest('sale_stock is not installed in this database')
        self.assertEqual(
            order.order_line._cb_guard_location(),
            (order.warehouse_id or self.warehouse).lot_stock_id)

    def test_overselling_is_still_refused(self):
        """The fallback must not weaken the guard it was written for."""
        with self.assertRaises(ValidationError):
            self._order(11.0)
