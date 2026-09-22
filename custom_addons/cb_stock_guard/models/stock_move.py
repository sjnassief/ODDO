# -*- coding: utf-8 -*-
"""Stock Guard on outgoing stock moves (delivery orders).

Only moves that *leave* a stock location are checked. Receipts, returns and
internal transfers into stock must stay unrestricted, otherwise nothing could
ever be put away.
"""

from odoo import _, api, models

from . import stock_guard as sg


class StockMove(models.Model):
    _inherit = "stock.move"

    # ------------------------------------------------------------------
    def _cb_guard_qty_in_product_uom(self):
        self.ensure_one()
        if not self.product_id:
            return 0.0
        qty = self.product_uom_qty or 0.0
        if self.product_uom and self.product_uom != self.product_id.uom_id:
            qty = self.product_uom._compute_quantity(
                qty, self.product_id.uom_id, rounding_method="HALF-UP"
            )
        return qty

    def _cb_guard_applies(self):
        """Outgoing only: internal stock -> somewhere that is not stock."""
        self.ensure_one()
        if not self.product_id:
            return False
        if self.state in ("done", "cancel"):
            return False
        src = self.location_id
        dest = self.location_dest_id
        if not src or src.usage not in ("internal", "transit"):
            return False
        if dest and dest.usage in ("internal", "transit"):
            return False  # internal transfer, not a depletion
        return True

    def _cb_guard_siblings_qty(self):
        self.ensure_one()
        guard = self.env["cb.stock.guard"]
        picking = self.picking_id
        if not picking:
            return 0.0
        siblings = picking.move_ids.filtered(
            lambda m: m.product_id == self.product_id
        )
        return guard._qty_already_on_document(
            siblings, self.product_id, exclude_line=self
        )

    # ------------------------------------------------------------------
    @api.onchange("product_id", "product_uom_qty", "product_uom")
    def _cb_onchange_check_stock(self):
        if not self._cb_guard_applies():
            return

        guard = self.env["cb.stock.guard"]
        settings = guard._guard_settings()
        if not settings["enabled"] or not settings["check_stock"]:
            return

        ok, message, remaining = guard._check(
            self.product_id,
            self._cb_guard_qty_in_product_uom(),
            siblings=self._cb_guard_siblings_qty(),
            location=self.location_id,
            scope_param=sg.P_STOCK,
        )
        if ok:
            return

        if settings["level"] == "block":
            allowed = remaining
            if self.product_uom and self.product_uom != self.product_id.uom_id:
                allowed = self.product_id.uom_id._compute_quantity(
                    remaining, self.product_uom, rounding_method="DOWN"
                )
            self.product_uom_qty = max(allowed, 0.0)

        return {
            "warning": {
                "title": _("Insufficient Stock"),
                "message": message,
            }
        }

    # ------------------------------------------------------------------
    @api.constrains("product_id", "product_uom_qty", "product_uom")
    def _cb_constrain_check_stock(self):
        guard = self.env["cb.stock.guard"]
        settings = guard._guard_settings()
        if not settings["enabled"] or not settings["check_stock"]:
            return
        if settings["level"] != "block":
            return
        # Procurement / MRP generate moves programmatically from rules that
        # have already reasoned about availability; re-checking them here
        # would deadlock legitimate replenishment.
        if self.env.context.get("cb_skip_stock_guard"):
            return

        for move in self:
            if not move._cb_guard_applies():
                continue
            guard._enforce(
                move.product_id,
                move._cb_guard_qty_in_product_uom(),
                siblings=move._cb_guard_siblings_qty(),
                location=move.location_id,
                scope_param=sg.P_STOCK,
            )
