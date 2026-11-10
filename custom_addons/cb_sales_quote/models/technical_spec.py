# -*- coding: utf-8 -*-
"""Technical specifications: where they are stored, and how they are printed.

One field, one shape
--------------------
The specifications are a **list of label / value pairs** on ``product.template``,
not a block of free HTML::

    Voltage           220 V
    No-load speed     11,000 rpm
    Disc diameter     125 mm

Free HTML was the obvious alternative and it is the wrong one. It prints
whatever it is given, which means the sheet's alignment depends on how the
salesperson pressed Enter, and a table pasted out of a supplier's PDF arrives
with its own fonts and widths and breaks the page. A list of pairs cannot be
malformed: the customer reads the labels down one column and the values down
the next.

It is also what makes the *annex* possible at all. The annex prints one block
per item, and a block whose content is a list can be laid out identically for
every product; a block whose content is arbitrary HTML cannot.

Where the specifications are managed
------------------------------------
On the product, under its own **Technical Specifications** tab, because the
same pump is quoted to ten customers and its specifications do not change
between them. The order carries only the *choice* of printing them
(``cb_print_mode``), never a copy of the values — so correcting a product
corrects every quotation still to be sent.
"""

from odoo import fields, models


class ProductTechnicalSpec(models.Model):
    """One line of a product's specification table."""

    _name = 'cb.product.tech.spec'
    _description = 'Technical specification'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    product_tmpl_id = fields.Many2one(
        'product.template', 'Product', required=True, ondelete='cascade',
        index=True)
    name = fields.Char(
        'Specification', required=True, translate=True,
        help="The label: «Voltage», «Disc diameter», «Capacity».")
    value = fields.Char(
        'Value', required=True, translate=True,
        help="The value: «220 V», «125 mm», «3 jaws».")
    note = fields.Char(
        'Note', translate=True,
        help="An optional remark printed under the value, e.g. «with 3 m "
             "cable».")


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    cb_tech_spec_ids = fields.One2many(
        'cb.product.tech.spec', 'product_tmpl_id', 'Technical Specifications',
        copy=True,
        help="Printed in the *Technical Data* annex of the quotation, one "
             "block per item. An item without specifications is left out of "
             "the annex, and a quotation whose items all have none prints no "
             "annex at all.")
