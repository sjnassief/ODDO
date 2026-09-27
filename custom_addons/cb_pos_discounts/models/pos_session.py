# -*- coding: utf-8 -*-
"""Ensure the hidden cashier-discount product reaches every POS session."""

from odoo import models


class PosSession(models.Model):
    _inherit = "pos.session"

    def _get_pos_ui_pos_config(self, params):
        # The config is loaded before products. Guarantee the many2one id is
        # already present in that payload even on a database upgraded from an
        # older version where the post-install hook has not yet run.
        self.config_id._cb_ensure_cashier_discount_product()
        return super()._get_pos_ui_pos_config(params)

    def _get_pos_ui_product_product(self, params):
        products = super()._get_pos_ui_product_product(params)
        discount_product = self.config_id.cb_cashier_discount_product_id
        if not discount_product:
            self.config_id._cb_ensure_cashier_discount_product()
            discount_product = self.config_id.cb_cashier_discount_product_id

        product_ids = {product["id"] for product in products}
        if discount_product and discount_product.id not in product_ids:
            Product = self.env["product.product"].with_context(**params["context"])
            extra = Product.search_read(
                [("id", "=", discount_product.id)],
                fields=params["search_params"]["fields"],
            )
            self._process_pos_ui_product_product(extra)
            products.extend(extra)
        return products
