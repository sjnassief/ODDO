# -*- coding: utf-8 -*-
"""Shared availability logic for every Stock Guard check.

One place decides *how much of a product may be sold*, so Sales, Invoicing,
Inventory and the POS can never drift apart in their answer.
"""

from odoo import _, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare, float_round

#: ``ir.config_parameter`` keys, all namespaced to the module.
P_ENABLED = "cb_stock_guard.enabled"
P_LEVEL = "cb_stock_guard.level"          # 'block' | 'warn'
P_BASIS = "cb_stock_guard.basis"          # 'free_qty' | 'qty_available'
P_SALE = "cb_stock_guard.check_sale"
P_INVOICE = "cb_stock_guard.check_invoice"
P_STOCK = "cb_stock_guard.check_stock"
P_POS = "cb_stock_guard.check_pos"

_DEFAULTS = {
    P_ENABLED: "1",
    P_LEVEL: "block",
    P_BASIS: "free_qty",
    P_SALE: "1",
    P_INVOICE: "1",
    P_STOCK: "1",
    P_POS: "1",
}


class CbStockGuard(models.AbstractModel):
    """Availability helper — no table, pure logic, callable from anywhere."""

    _name = "cb.stock.guard"
    _description = "CareerBook Stock Guard — availability rules"

    # ------------------------------------------------------------------
    # Settings access
    # ------------------------------------------------------------------
    def _param(self, key):
        icp = self.env["ir.config_parameter"].sudo()
        return icp.get_param(key, _DEFAULTS.get(key, ""))

    def _flag(self, key):
        return str(self._param(key)).strip() in ("1", "true", "True")

    def _guard_settings(self):
        """Everything the checkers (and the POS) need, in one dict."""
        return {
            "enabled": self._flag(P_ENABLED),
            "level": self._param(P_LEVEL) or "block",
            "basis": self._param(P_BASIS) or "free_qty",
            "check_sale": self._flag(P_SALE),
            "check_invoice": self._flag(P_INVOICE),
            "check_stock": self._flag(P_STOCK),
            "check_pos": self._flag(P_POS),
        }

    # ------------------------------------------------------------------
    # Applicability
    # ------------------------------------------------------------------
    def _is_tracked(self, product):
        """Only *storable* products have a stock level worth defending.

        Services and consumables are deliberately exempt: a consumable is by
        definition always available, and blocking one would stop legitimate
        sales of things the business does not count.
        """
        if not product or product.type != "product":
            return False
        if product.cb_allow_negative_stock:
            return False
        if product.categ_id and product.categ_id.cb_allow_negative_stock:
            return False
        return True

    # ------------------------------------------------------------------
    # Availability
    # ------------------------------------------------------------------
    def _available_qty(self, product, location=None, basis=None):
        """Sellable quantity of ``product`` in the product's own UoM.

        ``free_qty`` (on hand minus what other documents already reserved) is
        the honest number for "can I promise this to a customer today", so it
        is the default. ``qty_available`` is offered for businesses that
        reserve late and would find free_qty too strict.
        """
        basis = basis or self._param(P_BASIS) or "free_qty"
        product = product.sudo()
        if location:
            product = product.with_context(location=location.id)
        qty = product[basis if basis in ("free_qty", "qty_available") else "free_qty"]
        return float_round(qty, precision_rounding=product.uom_id.rounding)

    def _qty_already_on_document(self, lines, product, exclude_line=None):
        """Sum of the *same* product on sibling lines of one document.

        Without this, a 10-unit stock could be sold as five separate 10-unit
        lines on a single order — each line passing its own check.
        """
        total = 0.0
        for line in lines:
            if exclude_line is not None and line == exclude_line:
                continue
            if line == exclude_line:
                continue
            if line.product_id != product:
                continue
            total += line._cb_guard_qty_in_product_uom()
        return total

    # ------------------------------------------------------------------
    # Messaging
    # ------------------------------------------------------------------
    def _shortage_message(self, product, requested, available, siblings=0.0):
        uom = product.uom_id.name or ""
        lines = [
            _("Not enough stock for “%s”.", product.display_name),
            "",
            _("Requested:  %(qty)s %(uom)s",
              qty=self._fmt(requested, product), uom=uom),
        ]
        if siblings:
            lines.append(
                _("Already on this document:  %(qty)s %(uom)s",
                  qty=self._fmt(siblings, product), uom=uom)
            )
        lines.append(
            _("Available:  %(qty)s %(uom)s",
              qty=self._fmt(available, product), uom=uom)
        )
        return "\n".join(lines)

    def _fmt(self, qty, product):
        rounding = product.uom_id.rounding or 0.01
        value = float_round(qty, precision_rounding=rounding)
        return ("%g" % value)

    # ------------------------------------------------------------------
    # The single entry point used by every model
    # ------------------------------------------------------------------
    def _check(self, product, requested, siblings=0.0, location=None,
               scope_param=None):
        """Return ``(ok, message, available)``.

        ``ok`` is False only when the guard is enabled, in ``block`` mode,
        the product is tracked and the request exceeds availability.
        """
        settings = self._guard_settings()
        if not settings["enabled"]:
            return True, "", 0.0
        if scope_param and not self._flag(scope_param):
            return True, "", 0.0
        if not self._is_tracked(product):
            return True, "", 0.0
        if requested <= 0:
            return True, "", 0.0

        available = self._available_qty(product, location, settings["basis"])
        remaining = available - siblings
        rounding = product.uom_id.rounding or 0.01

        if float_compare(requested, remaining, precision_rounding=rounding) <= 0:
            return True, "", remaining

        message = self._shortage_message(product, requested, available, siblings)
        return False, message, max(remaining, 0.0)

    def _enforce(self, product, requested, siblings=0.0, location=None,
                 scope_param=None):
        """``_check`` + raise. Used by ``@api.constrains`` backstops."""
        ok, message, _remaining = self._check(
            product, requested, siblings, location, scope_param
        )
        if not ok and self._param(P_LEVEL) == "block":
            raise ValidationError(message)
        return ok, message
