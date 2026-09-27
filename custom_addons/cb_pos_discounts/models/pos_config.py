# -*- coding: utf-8 -*-
"""Hidden tax-aware product used by the cashier's whole-ticket discount."""

from odoo import api, fields, models
from odoo.osv.expression import OR


class PosConfig(models.Model):
    _inherit = "pos.config"

    cb_cashier_discount_product_id = fields.Many2one(
        "product.product",
        string="Cashier Discount Product",
        readonly=True,
        copy=False,
        ondelete="restrict",
        help="Technical hidden product used to post whole-ticket discounts "
             "entered by the cashier.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        configs = super().create(vals_list)
        configs._cb_ensure_cashier_discount_product()
        return configs

    def _cb_ensure_cashier_discount_product(self):
        """Assign one invisible discount product per company.

        There is deliberately no setup screen for the cashier to visit. The
        product is a bookkeeping vehicle only: it is loaded as a POS special
        product and therefore cannot appear as a sellable product tile.
        """
        Product = self.env["product.product"].sudo()
        category = self.env.ref("product.product_category_all", raise_if_not_found=False)

        for config in self.filtered(lambda conf: not conf.cb_cashier_discount_product_id):
            code = "CB-POS-DISCOUNT-%s" % config.company_id.id
            product = Product.search([
                ("default_code", "=", code),
                ("company_id", "in", (False, config.company_id.id)),
            ], limit=1)
            if not product:
                product = Product.with_company(config.company_id).create({
                    "name": "POS Cashier Discount",
                    "default_code": code,
                    "detailed_type": "service",
                    "sale_ok": True,
                    "purchase_ok": False,
                    "available_in_pos": False,
                    "list_price": 0.0,
                    "categ_id": category.id if category else False,
                    "company_id": config.company_id.id,
                })
            config.cb_cashier_discount_product_id = product
        return True

    def open_ui(self):
        self._cb_ensure_cashier_discount_product()
        return super().open_ui()

    def _get_special_products(self):
        # Odoo calls this on an empty ``env['pos.config']`` recordset while
        # building the POS payload, so retrieve the assigned products from all
        # configs just like the core global-discount addon does.
        products = self.search([]).mapped("cb_cashier_discount_product_id")
        return super()._get_special_products() | products

    def _get_available_product_domain(self):
        domain = super()._get_available_product_domain()
        return OR([domain, [("id", "=", self.cb_cashier_discount_product_id.id)]])
