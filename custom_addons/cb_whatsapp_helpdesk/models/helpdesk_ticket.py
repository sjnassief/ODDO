# -*- coding: utf-8 -*-
"""WhatsApp / Call on helpdesk tickets."""

from odoo import models


class HelpdeskTicket(models.Model):
    _name = "helpdesk.ticket"
    _inherit = ["helpdesk.ticket", "cb.whatsapp.mixin"]

    def _cb_phone_field_priority(self):
        """The ticket holds no phone of its own, so everything comes from
        the linked contact — resolved via ``_cb_partner_for_phone``."""
        return []

    def _cb_partner_for_phone(self):
        self.ensure_one()
        return self.partner_id

    def _cb_template_context(self):
        values = super()._cb_template_context()

        # `partner_name` is filled for tickets raised by someone who is not
        # yet a contact, which is common for inbound support.
        customer = (self.partner_id.name if self.partner_id else "") \
            or self.partner_name or ""

        values.update({
            "customer_name": customer,
            "record_name": self.display_name or "",
            "ticket_name": self.name or "",
            "ticket_number": self.number or "",
        })
        return values
