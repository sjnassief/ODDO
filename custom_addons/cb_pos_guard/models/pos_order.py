# -*- coding: utf-8 -*-
"""A line sold below cost has to be a decision, not an accident."""

from odoo import _, api, models
from odoo.exceptions import UserError

PARAM_BLOCK_BELOW_COST = 'cb_pos_guard.block_below_cost'
PARAM_MANAGER_BYPASS = 'cb_pos_guard.manager_bypass'

FALSE_VALUES = ('False', 'false', '0', '')


class PosOrderLine(models.Model):
    _inherit = 'pos.order.line'

    @api.model
    def _cb_param(self, key, default):
        return self.env['ir.config_parameter'].sudo().get_param(key, default)

    @api.model
    def _cb_check_below_cost(self, vals_list):
        if self._cb_param(PARAM_BLOCK_BELOW_COST, 'True') in FALSE_VALUES:
            return
        if (self._cb_param(PARAM_MANAGER_BYPASS, 'True') not in FALSE_VALUES
                and self.env.user.has_group('point_of_sale.group_pos_manager')):
            return

        Product = self.env['product.product']
        for vals in vals_list:
            product = Product.browse(vals.get('product_id')).exists()
            if not product or product.standard_price <= 0:
                continue
            quantity = vals.get('qty') or 0.0
            if quantity <= 0:
                continue                       # returns are not a price decision
            price = vals.get('price_unit') or 0.0
            discount = vals.get('discount') or 0.0
            net = price * (1 - discount / 100.0)
            if net + 1e-6 < product.standard_price:
                raise UserError(_(
                    '%(product)s costs %(cost).2f and the line is %(price).2f '
                    '(after discount). Selling below cost is blocked: a manager '
                    'can do it from a manager account.',
                    product=product.display_name,
                    cost=product.standard_price,
                    price=net))

    @api.model_create_multi
    def create(self, vals_list):
        self._cb_check_below_cost(vals_list)
        return super().create(vals_list)
