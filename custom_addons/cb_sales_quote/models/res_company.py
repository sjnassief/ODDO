# -*- coding: utf-8 -*-
"""The switches of the sheet, on the company.

They live on ``res.company`` and not in ``ir.config_parameter`` because a
quotation sheet is a **multi-company** document: a group with two shops prints
two different letterheads from one database, and only the company record knows
which is which. Settings → Sales edits them (``res.config.settings``), the QWeb
template reads them.
"""

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    #: Arabic + English labels side by side in the sheet's headers.
    cb_quote_bilingual = fields.Boolean(
        'Bilingual sheet (Arabic + English)', default=True,
        help="Print every fixed label of the quotation sheet in Arabic and in "
             "English, side by side. Product names are printed exactly as "
             "stored, in whatever language they were written.")
    #: The picture column.
    cb_quote_show_images = fields.Boolean(
        'Show the product picture', default=True,
        help="Print a picture column. When no line of a document has a "
             "picture, the column is dropped by itself.")
    #: The brand column.
    cb_quote_show_brand = fields.Boolean(
        'Show the brand column', default=True,
        help="Print a brand column. Like the picture column, it disappears on "
             "a document where no line has a brand.")
    #: A line under the table, above the totals: warranty, delivery, payment.
    cb_quote_note = fields.Html(
        'Sheet notes', translate=True,
        help="Printed under the lines table of the quotation sheet — "
             "warranty, delivery time, payment conditions.")
    #: The tagline in the letterhead, next to the company name.
    cb_quote_tagline = fields.Char(
        'Sheet tagline', translate=True,
        help="Small line next to the company name in the letterhead, e.g. "
             "'Welding & workshop equipment'.")
