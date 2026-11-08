# -*- coding: utf-8 -*-
"""The brand on the product, and where the sheet finds it."""

from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    brand_id = fields.Many2one(
        'cb.product.brand', 'Brand', index=True, ondelete='set null',
        help="Printed in the *Brand* column of the quotation sheet. When a "
             "product has no brand, the one typed on the quotation line is "
             "used instead.")
