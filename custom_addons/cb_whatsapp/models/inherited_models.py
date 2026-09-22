# -*- coding: utf-8 -*-
"""Attach the WhatsApp / Call actions to res.partner.

Only ``res.partner`` is extended here, because it is the one model
guaranteed to exist (it comes from ``base``).

CRM, Sales, Invoicing and Helpdesk are covered by the auto-installing bridge
modules ``cb_whatsapp_sales`` and ``cb_whatsapp_helpdesk``. Inheriting a
model whose module is not installed raises at registry build time, so those
inherits cannot live here without making this module depend on — and
therefore force the installation of — every one of those apps.
"""

from odoo import models


class ResPartner(models.Model):
    _name = "res.partner"
    _inherit = ["res.partner", "cb.whatsapp.mixin"]

    def _cb_partner_for_phone(self):
        """A contact is its own customer."""
        self.ensure_one()
        return self

    def _cb_country_for_phone(self):
        self.ensure_one()
        return self.country_id or self.env.company.country_id

    def _cb_template_context(self):
        values = super()._cb_template_context()
        values.update({
            "customer_name": self.name or "",
            "record_name": self.name or "",
        })
        return values
