# -*- coding: utf-8 -*-
"""Stock Guard on sale order lines.

Two layers, deliberately:

* ``@api.onchange`` fires while the user is still editing — it clamps the
  quantity back to what is available and raises the warning *before* the
  wrong number is ever committed. This is the behaviour that was asked for
  ("يمنعه وهو بيضيف وليس بعد ما يضيف").
* ``@api.constrains`` is the backstop. Onchanges do not run for XML-RPC
  writes, imports or automated flows, so without this the rule would be
  advisory only.
"""

from odoo import _, api, models

from . import stock_guard as sg


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    # ------------------------------------------------------------------
    def _cb_guard_qty_in_product_uom(self):
        """This line's demand, normalised to the product's own UoM.

        Comparing a "Dozen" line against a stock level counted in "Units"
        would otherwise pass a 12x oversell straight through.
        """
        self.ensure_one()
        if not self.product_id:
            return 0.0
        qty = self.product_uom_qty or 0.0
        if self.product_uom and self.product_uom != self.product_id.uom_id:
            qty = self.product_uom._compute_quantity(
                qty, self.product_id.uom_id, rounding_method="HALF-UP"
            )
        return qty

    def _cb_guard_location(self):
        """Warehouse stock location for this line, when one is determined.

        ``sale.order.warehouse_id`` is a field of **sale_stock**, and this
        module deliberately does not depend on it (``stock`` and
        ``sale_management`` are enough). Reading it directly raised

            AttributeError: 'sale.order' object has no attribute
            'warehouse_id'

        on *every* sale order line — the guard runs from the onchange while the
        line is typed and again from the constraint when it is saved, so the
        whole quotation screen answered "Odoo Server Error" on a database
        without ``sale_stock`` (which is the default in this image: the module
        is not in ``deploy/lean-addons.txt``).

        With ``sale_stock`` installed the order's warehouse is used, exactly
        as before. Without it the company's first warehouse is used instead —
        the same stock level the invoice-side guard already reads.
        """
        self.ensure_one()
        order = self.order_id
        if not order:
            return None
        warehouse = getattr(order, 'warehouse_id', None)     # sale_stock
        if not warehouse:
            warehouse = self.env['stock.warehouse'].search(
                [('company_id', '=', (order.company_id or self.env.company).id)],
                limit=1)
        return warehouse.lot_stock_id if warehouse else None

    def _cb_guard_siblings_qty(self):
        """Same product on the rest of the order (see guard._qty_already...)."""
        self.ensure_one()
        guard = self.env["cb.stock.guard"]
        siblings = self.order_id.order_line.filtered(
            lambda l: l.product_id == self.product_id and l.display_type is False
        )
        return guard._qty_already_on_document(
            siblings, self.product_id, exclude_line=self
        )

    # ------------------------------------------------------------------
    # Layer 1 — live, while typing
    # ------------------------------------------------------------------
    @api.onchange("product_id", "product_uom_qty", "product_uom")
    def _cb_onchange_check_stock(self):
        if self.display_type or not self.product_id:
            return
        # Delivered lines describe the past; clamping them would corrupt
        # history rather than prevent a mistake.
        if self.qty_delivered:
            return

        guard = self.env["cb.stock.guard"]
        settings = guard._guard_settings()
        if not settings["enabled"] or not settings["check_sale"]:
            return

        requested = self._cb_guard_qty_in_product_uom()
        ok, message, remaining = guard._check(
            self.product_id,
            requested,
            siblings=self._cb_guard_siblings_qty(),
            location=self._cb_guard_location(),
            scope_param=sg.P_SALE,
        )
        if ok:
            return

        if settings["level"] == "block":
            # Clamp back to the maximum that *is* available, expressed in the
            # line's own UoM, then tell the user why the number moved.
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
    # Layer 2 — backstop for writes that skip the UI
    # ------------------------------------------------------------------
    @api.constrains("product_id", "product_uom_qty", "product_uom")
    def _cb_constrain_check_stock(self):
        guard = self.env["cb.stock.guard"]
        settings = guard._guard_settings()
        if not settings["enabled"] or not settings["check_sale"]:
            return
        if settings["level"] != "block":
            return
        if self.env.context.get("cb_skip_stock_guard"):
            return

        for line in self:
            if line.display_type or not line.product_id or line.qty_delivered:
                continue
            guard._enforce(
                line.product_id,
                line._cb_guard_qty_in_product_uom(),
                siblings=line._cb_guard_siblings_qty(),
                location=line._cb_guard_location(),
                scope_param=sg.P_SALE,
            )
