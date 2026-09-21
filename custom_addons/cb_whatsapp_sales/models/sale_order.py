# -*- coding: utf-8 -*-
"""WhatsApp / Call on sales orders and quotations."""

from odoo import models


class SaleOrder(models.Model):
    _name = "sale.order"
    _inherit = ["sale.order", "cb.whatsapp.mixin"]

    def _cb_partner_for_phone(self):
        """Prefer the delivery/invoice contact actually handling the order.

        The commercial partner is often a company record with a switchboard
        number, while ``partner_id`` is the person who placed the order and
        will answer their mobile.
        """
        self.ensure_one()
        return self.partner_id or self.partner_invoice_id

    def _cb_template_context(self):
        values = super()._cb_template_context()
        amount = ""
        if self.amount_total:
            amount = f"{self.amount_total:,.2f} {self.currency_id.name or ''}".strip()

        values.update({
            "record_name": self.name or "",
            "order_name": self.name or "",
            "amount": amount,
        })
        return values
