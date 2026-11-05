# -*- coding: utf-8 -*-
"""Company-level brand defaults.

Keeps the CareerBook color pair in sync with `res.company`, which is what
Odoo's transactional email layouts and PDF document layouts read from.
"""

from odoo import models, fields

CB_NAVY = "#002244"
CB_TEAL = "#00BFA5"


class ResCompany(models.Model):
    _inherit = "res.company"

    primary_color = fields.Char(default=CB_NAVY)
    secondary_color = fields.Char(default=CB_TEAL)


class ResCompanyInvoiceOptions(models.Model):
    """What an invoice prints — nine switches, one per block of the report.

    They live on ``res.company`` (and not in ``ir.config_parameter``) because
    the invoice is a **multi-company** document: a holding company and its
    subsidiary must be able to print different invoices from the same database.
    Settings → Invoicing edits them through ``res.config.settings``
    (``models/res_config_settings.py``), and
    ``views/report_invoice.xml`` reads them.
    """

    _inherit = "res.company"

    #: Discount (%) column of the lines table.
    cb_invoice_show_discount = fields.Boolean(
        "Show the discount column", default=True)
    #: Taxes column of the lines table.
    cb_invoice_show_taxes = fields.Boolean(
        "Show the tax column", default=True)
    #: Line numbers, in front of the description.
    cb_invoice_show_line_numbers = fields.Boolean(
        "Number the invoice lines", default=True)
    #: The amount written in words under the totals.
    cb_invoice_show_amount_words = fields.Boolean(
        "Total amount in words", default=True)
    #: The note of the payment term ("Payment within 30 days").
    cb_invoice_show_payment_term = fields.Boolean(
        "Show the payment term note", default=True)
    #: The payment QR code (Swiss QR / SEPA).
    cb_invoice_show_qr = fields.Boolean("Show the payment QR code", default=True)
    #: Bank name, IBAN and account holder of the invoice.
    cb_invoice_show_bank = fields.Boolean("Show the bank account", default=False)
    #: `cb_invoice_terms`, printed at the bottom of the invoice.
    cb_invoice_show_notes = fields.Boolean("Show the notes", default=True)
    #: "Page 2 / 5" in the footer (our three layouts).
    cb_invoice_page_numbers = fields.Boolean(
        "Page numbers in the footer", default=True)

    cb_invoice_terms = fields.Html(
        "Invoice notes",
        translate=True,
        help="Printed at the bottom of every invoice when 'Show the notes' is "
             "on. Terms and conditions, warranty, a thank-you note…",
        default=lambda self: (
            "<p>Thank you for your business.</p>"
        ),
    )
