# -*- coding: utf-8 -*-
"""WhatsApp / Call on invoices — mainly for payment follow-up."""

from odoo import fields, models


class AccountMove(models.Model):
    _name = "account.move"
    _inherit = ["account.move", "cb.whatsapp.mixin"]

    def _cb_partner_for_phone(self):
        self.ensure_one()
        return self.partner_id

    def _cb_template_context(self):
        values = super()._cb_template_context()

        currency = self.currency_id.name or ""
        amount = f"{self.amount_total:,.2f} {currency}".strip() \
            if self.amount_total else ""
        due = f"{self.amount_residual:,.2f} {currency}".strip() \
            if self.amount_residual else ""

        due_date = ""
        if self.invoice_date_due:
            # Formatted in the *customer's* locale, since the message is
            # written for them.
            due_date = fields.Date.to_string(self.invoice_date_due)
            lang_code = self._cb_template_lang()
            lang = self.env["res.lang"]._lang_get(lang_code)
            if lang:
                due_date = self.invoice_date_due.strftime(lang.date_format)

        values.update({
            "record_name": self.name or "",
            "order_name": self.name or "",
            "amount": amount,
            "amount_due": due,
            "due_date": due_date,
        })
        return values
