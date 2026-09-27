# -*- coding: utf-8 -*-
"""The server-side backstop for Point of Sale stock protection.

The keypad check is intentionally instant and works offline, but browser data
is only a convenience layer: it can be stale, queued for later synchronising,
or altered by an RPC client.  This constraint is the authoritative check that
runs when POS order lines reach Odoo.
"""

from odoo import api, models


_P_POS = "cb_stock_guard.check_pos"


class PosOrder(models.Model):
    _inherit = "pos.order"

    def _cb_guard_pos_enabled(self):
        settings = self.env["cb.stock.guard"]._guard_settings()
        return settings["enabled"] and settings["check_pos"]

    def _should_create_picking_real_time(self):
        """Deduct guarded POS sales at payment, not at session close.

        Odoo normally lets a company defer POS stock movements until closing
        the whole session.  That leaves the inventory unchanged for hours and
        makes an availability guard unreliable.  Guarded POS orders instead
        receive their standard Odoo picking immediately.  The session override
        handles any older, still-unpicked orders once at closing, so there is
        no double deduction.
        """
        if self._cb_guard_pos_enabled():
            return True
        return super()._should_create_picking_real_time()


class PosOrderLine(models.Model):
    _inherit = "pos.order.line"

    def _cb_guard_location(self):
        self.ensure_one()
        return self.order_id.config_id.picking_type_id.default_location_src_id

    def _cb_guard_siblings_qty(self):
        """Same-product quantities on the rest of this POS ticket."""
        self.ensure_one()
        siblings = self.order_id.lines.filtered(
            lambda line: line.product_id == self.product_id
            and line.id != self.id
            and line.qty > 0
        )
        return sum(siblings.mapped("qty"))

    @api.constrains("product_id", "qty", "order_id")
    def _cb_constrain_check_stock(self):
        """Reject an oversell even when the UI/offline cache is bypassed."""
        guard = self.env["cb.stock.guard"]
        settings = guard._guard_settings()
        if (
            not settings["enabled"]
            or not settings["check_pos"]
            or settings["level"] != "block"
            or self.env.context.get("cb_skip_stock_guard")
        ):
            return

        for line in self:
            # Negative quantities are refunds; zero and non-storable products
            # are intentionally outside Stock Guard's scope.
            if not line.order_id or not line.product_id or line.qty <= 0:
                continue
            guard._enforce(
                line.product_id,
                line.qty,
                siblings=line._cb_guard_siblings_qty(),
                location=line._cb_guard_location(),
                scope_param=_P_POS,
            )
