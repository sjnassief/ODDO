# -*- coding: utf-8 -*-
"""Settings → Invoicing → *CareerBook invoice*.

``res.config.settings`` is a transient wizard with one record per save, so the
values cannot live here: every field below is a ``related`` on ``company_id``
with ``readonly=False``, which makes the Settings page read and write the
company itself — multi-company included (Odoo switches ``company_id`` when the
user changes company in the switcher).

The block is added to the Invoicing app by
``views/res_config_settings_views.xml``, which is loaded only when ``account``
is installed.
"""

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    cb_invoice_show_discount = fields.Boolean(
        related='company_id.cb_invoice_show_discount', readonly=False)
    cb_invoice_show_taxes = fields.Boolean(
        related='company_id.cb_invoice_show_taxes', readonly=False)
    cb_invoice_show_line_numbers = fields.Boolean(
        related='company_id.cb_invoice_show_line_numbers', readonly=False)
    cb_invoice_show_amount_words = fields.Boolean(
        related='company_id.cb_invoice_show_amount_words', readonly=False)
    cb_invoice_show_payment_term = fields.Boolean(
        related='company_id.cb_invoice_show_payment_term', readonly=False)
    cb_invoice_show_qr = fields.Boolean(
        related='company_id.cb_invoice_show_qr', readonly=False)
    cb_invoice_show_bank = fields.Boolean(
        related='company_id.cb_invoice_show_bank', readonly=False)
    cb_invoice_show_notes = fields.Boolean(
        related='company_id.cb_invoice_show_notes', readonly=False)
    cb_invoice_page_numbers = fields.Boolean(
        related='company_id.cb_invoice_page_numbers', readonly=False)
    cb_invoice_terms = fields.Html(
        related='company_id.cb_invoice_terms', readonly=False)
