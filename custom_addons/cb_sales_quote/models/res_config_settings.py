# -*- coding: utf-8 -*-
"""Settings → Sales → *Quotation sheet*.

Every field is a ``related`` on ``company_id`` with ``readonly=False``: the
transient wizard is thrown away when the page is saved, the company is not.
"""

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    cb_quote_bilingual = fields.Boolean(
        related='company_id.cb_quote_bilingual', readonly=False)
    cb_quote_show_images = fields.Boolean(
        related='company_id.cb_quote_show_images', readonly=False)
    cb_quote_show_brand = fields.Boolean(
        related='company_id.cb_quote_show_brand', readonly=False)
    cb_quote_note = fields.Html(
        related='company_id.cb_quote_note', readonly=False)
    cb_quote_tagline = fields.Char(
        related='company_id.cb_quote_tagline', readonly=False)
