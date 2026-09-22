# -*- coding: utf-8 -*-
"""WhatsApp / Call on CRM leads and opportunities."""

from odoo import models


class CrmLead(models.Model):
    _name = "crm.lead"
    _inherit = ["crm.lead", "cb.whatsapp.mixin"]

    def _cb_phone_field_priority(self):
        """Mobile first — WhatsApp needs one, and leads often carry both."""
        return ["mobile", "phone", "phone_sanitized"]

    def _cb_country_for_phone(self):
        """A lead carries its own country, which is more specific than the
        partner's (the contact may sit in a different territory)."""
        self.ensure_one()
        if self.country_id:
            return self.country_id
        return super()._cb_country_for_phone()

    def _cb_template_context(self):
        values = super()._cb_template_context()

        # `contact_name` is the person; `partner_name` the company. For a
        # WhatsApp greeting the person's name is the right one, falling back
        # to whatever we have.
        customer = self.contact_name or self.partner_name or \
            (self.partner_id.name if self.partner_id else "") or ""

        revenue = ""
        if self.expected_revenue:
            currency = self.company_currency or self.env.company.currency_id
            revenue = f"{self.expected_revenue:,.2f} {currency.name or ''}".strip()

        values.update({
            "customer_name": customer,
            "record_name": self.name or "",
            "opportunity": self.name or "",
            "expected_revenue": revenue,
        })
        return values
