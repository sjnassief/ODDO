# -*- coding: utf-8 -*-
"""Per-product / per-category opt-out.

Not every storable product should be defended: drop-shipped goods, made-to-
order items and pre-orders are legitimately sold before they exist. Rather
than force the whole guard off, these flags carve out the exceptions.
"""

from odoo import fields, models


class ProductCategory(models.Model):
    _inherit = "product.category"

    cb_allow_negative_stock = fields.Boolean(
        string="Allow Overselling",
        help="Products in this category may be sold below zero stock — the "
             "CareerBook Stock Guard will not block them. Use for drop-"
             "shipped or made-to-order goods.",
    )


class ProductTemplate(models.Model):
    _inherit = "product.template"

    cb_allow_negative_stock = fields.Boolean(
        string="Allow Overselling",
        help="Sell this product even when stock is insufficient. Overrides "
             "the CareerBook Stock Guard for this product only.",
    )


class ProductProduct(models.Model):
    _inherit = "product.product"

    # Read-through to the template so the guard can test a variant directly.
    cb_allow_negative_stock = fields.Boolean(
        related="product_tmpl_id.cb_allow_negative_stock",
        store=False,
        readonly=True,
    )
    cb_stock_guard_exempt = fields.Boolean(
        string="Exempt from Stock Guard",
        compute="_compute_cb_stock_guard_exempt",
        help="Technical field sent to the Point of Sale. It combines the "
             "per-product and per-category overselling exceptions.",
    )

    def _compute_cb_stock_guard_exempt(self):
        for product in self:
            product.cb_stock_guard_exempt = bool(
                product.cb_allow_negative_stock
                or product.categ_id.cb_allow_negative_stock
            )
