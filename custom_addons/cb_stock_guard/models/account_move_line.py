# -*- coding: utf-8 -*-
"""Stock Guard on customer invoice lines.

Scope note: only **customer invoices** (``out_invoice``) are checked. A
vendor bill *increases* stock, and a credit note returns it, so applying the
rule there would block perfectly valid documents.

Invoices raised *from* a delivered sale order are also skipped — the goods
have already left the building, and refusing to invoice them would leave
revenue unrecorded for stock that is genuinely gone.
"""

from odoo import _, api, models

from . import stock_guard as sg


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    # ------------------------------------------------------------------
    def _cb_guard_qty_in_product_uom(self):
        self.ensure_one()
        if not self.product_id:
            return 0.0
        qty = self.quantity or 0.0
        if self.product_uom_id and self.product_uom_id != self.product_id.uom_id:
            qty = self.product_uom_id._compute_quantity(
                qty, self.product_id.uom_id, rounding_method="HALF-UP"
            )
        return qty

    def _cb_guard_applies(self):
        """True only for a fresh customer invoice line on a real product."""
        self.ensure_one()
        if self.display_type in ("line_section", "line_note"):
            return False
        if not self.product_id:
            return False
        if self.move_id.move_type != "out_invoice":
            return False
        # Already-delivered sale lines: the stock movement is history.
        if self.sale_line_ids and any(self.sale_line_ids.mapped("qty_delivered")):
            return False
        return True

    def _cb_guard_siblings_qty(self):
        self.ensure_one()
        guard = self.env["cb.stock.guard"]
        siblings = self.move_id.invoice_line_ids.filtered(
            lambda l: l.product_id == self.product_id
            and l.display_type not in ("line_section", "line_note")
        )
        return guard._qty_already_on_document(
            siblings, self.product_id, exclude_line=self
        )

    # ------------------------------------------------------------------
    @api.onchange("product_id", "quantity", "product_uom_id")
    def _cb_onchange_check_stock(self):
        if not self._cb_guard_applies():
            return

        guard = self.env["cb.stock.guard"]
        settings = guard._guard_settings()
        if not settings["enabled"] or not settings["check_invoice"]:
            return

        ok, message, remaining = guard._check(
            self.product_id,
            self._cb_guard_qty_in_product_uom(),
            siblings=self._cb_guard_siblings_qty(),
            scope_param=sg.P_INVOICE,
        )
        if ok:
            return

        if settings["level"] == "block":
            allowed = remaining
            if self.product_uom_id and self.product_uom_id != self.product_id.uom_id:
                allowed = self.product_id.uom_id._compute_quantity(
                    remaining, self.product_uom_id, rounding_method="DOWN"
                )
            self.quantity = max(allowed, 0.0)

        return {
            "warning": {
                "title": _("Insufficient Stock"),
                "message": message,
            }
        }

    # ------------------------------------------------------------------
    @api.constrains("product_id", "quantity", "product_uom_id")
    def _cb_constrain_check_stock(self):
        guard = self.env["cb.stock.guard"]
        settings = guard._guard_settings()
        if not settings["enabled"] or not settings["check_invoice"]:
            return
        if settings["level"] != "block":
            return
        if self.env.context.get("cb_skip_stock_guard"):
            return

        for line in self:
            if not line._cb_guard_applies():
                continue
            guard._enforce(
                line.product_id,
                line._cb_guard_qty_in_product_uom(),
                siblings=line._cb_guard_siblings_qty(),
                scope_param=sg.P_INVOICE,
            )
