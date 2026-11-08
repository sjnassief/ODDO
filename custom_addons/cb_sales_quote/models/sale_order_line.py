# -*- coding: utf-8 -*-
"""What the sheet prints, per line, beyond the standard columns.

Two fields, and one of them is a *decision*:

``brand_id``
    Related to the product, but with ``readonly=False``: the related value is
    proposed, and the salesperson may type something else on the line. A
    supplier who re-badges the same welding machine under his own name is a
    real case, and it must not need a new product record.

``cb_image_256``
    The picture the sheet prints, resolved in one place: the line's own picture
    (if the salesperson pasted one) first, then the product's, then the
    template's. It is a ``Binary`` related field rather than a helper called
    from QWeb because a QWeb expression cannot fall back through two
    many2one hops without four nested ``t-if``s per row.
"""

from odoo import api, fields, models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    brand_id = fields.Many2one(
        'cb.product.brand', 'Brand',
        compute='_compute_brand_id', store=True, readonly=False, precompute=True,
        help="Proposed from the product; change it here when the machine is "
             "re-badged.")
    cb_line_image = fields.Image(
        'Line picture', max_width=512, max_height=512,
        help="Overrides the product picture on the quotation sheet.")
    cb_image_256 = fields.Image(
        'Picture', compute='_compute_cb_image_256')

    @api.depends('product_id.brand_id')
    def _compute_brand_id(self):
        for line in self:
            line.brand_id = line.product_id.brand_id or line.brand_id

    @api.depends('cb_line_image', 'product_id.image_256')
    def _compute_cb_image_256(self):
        for line in self:
            line.cb_image_256 = line.cb_line_image or line.product_id.image_256
