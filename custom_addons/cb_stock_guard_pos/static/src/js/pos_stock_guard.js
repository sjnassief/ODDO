/** @odoo-module **/
/**
 * CareerBook Stock Guard — Point of Sale
 * =====================================
 *
 * Refuses a quantity that exceeds available stock *at the keypad*, so the
 * cashier is stopped mid-entry rather than at payment time.
 *
 * Why the check lives in `set_quantity` rather than in a validation step:
 * `set_quantity` is the single funnel every path goes through — the numpad,
 * the barcode scanner, clicking a product tile a second time, and the
 * quantity field in the order list. Patching it once covers them all, and
 * returning `false` makes the POS discard the input, leaving the previous
 * (valid) quantity on screen.
 *
 * The POS is offline-first, so availability comes from the snapshot loaded
 * with the session and is decremented locally as lines are added. That keeps
 * the guard working with no network — which matters because this deployment
 * also runs the offline-POS module.
 */

import { Orderline } from "@point_of_sale/app/store/models";
import { ErrorPopup } from "@point_of_sale/app/errors/popups/error_popup";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

patch(Orderline.prototype, {
    /**
     * Settings pushed from the server with the session payload.
     */
    _cbGuardSettings() {
        return (this.pos && this.pos.cb_stock_guard_settings) || { enabled: false };
    },

    /**
     * Does this product participate in the guard at all?
     * Mirrors `cb.stock.guard._is_tracked` on the server.
     */
    _cbGuardTracked(product) {
        if (!product) {
            return false;
        }
        if (product.type !== "product") {
            return false; // services & consumables are never counted
        }
        if (product.cb_allow_negative_stock) {
            return false;
        }
        return true;
    },

    /**
     * Stock available for this product, from the session snapshot.
     */
    _cbGuardAvailable(product) {
        const settings = this._cbGuardSettings();
        const basis = settings.basis === "qty_available" ? "qty_available" : "free_qty";
        const value = product[basis];
        return typeof value === "number" ? value : 0;
    },

    /**
     * Quantity of the same product already committed on *other* lines of
     * the current order. Without this, the same item could be split across
     * two lines to slip past the limit.
     */
    _cbGuardQtyOnOtherLines(product) {
        if (!this.order) {
            return 0;
        }
        let total = 0;
        for (const line of this.order.get_orderlines()) {
            if (line === this) {
                continue;
            }
            if (line.get_product() && line.get_product().id === product.id) {
                total += line.get_quantity();
            }
        }
        return total;
    },

    /**
     * @override
     * Block the input before it is applied when it would oversell.
     */
    set_quantity(quantity, keep_price) {
        const settings = this._cbGuardSettings();
        const product = this.get_product();

        if (!settings.enabled || !this._cbGuardTracked(product)) {
            return super.set_quantity(quantity, keep_price);
        }

        // Parse exactly the way core does, so "" / "remove" and refund
        // flows keep their special meaning and fall through untouched.
        const requested =
            typeof quantity === "number" ? quantity : parseFloat(quantity || 0);

        if (!isFinite(requested) || requested <= 0) {
            return super.set_quantity(quantity, keep_price);
        }
        // Refund lines carry negative quantities and are governed by core's
        // own max-refund rule; stock is irrelevant there.
        if (this.refunded_orderline_id) {
            return super.set_quantity(quantity, keep_price);
        }

        const available = this._cbGuardAvailable(product);
        const siblings = this._cbGuardQtyOnOtherLines(product);
        const remaining = available - siblings;

        // Small epsilon so float noise never blocks an exact-stock sale.
        if (requested <= remaining + 0.00001) {
            return super.set_quantity(quantity, keep_price);
        }

        const uom = (product.uom_id && product.uom_id[1]) || "";
        const body = [
            _t("Not enough stock for “%s”.", product.display_name),
            "",
            _t("Requested: %s %s", this._cbGuardFmt(requested), uom),
            siblings
                ? _t("Already on this order: %s %s", this._cbGuardFmt(siblings), uom)
                : null,
            _t("Available: %s %s", this._cbGuardFmt(Math.max(remaining, 0)), uom),
        ]
            .filter(Boolean)
            .join("\n");

        if (settings.level === "warn") {
            this.env.services.popup.add(ErrorPopup, {
                title: _t("Low Stock"),
                body: body,
            });
            return super.set_quantity(quantity, keep_price);
        }

        this.env.services.popup.add(ErrorPopup, {
            title: _t("Insufficient Stock"),
            body: body,
        });
        // `false` tells the POS the input was rejected: the line keeps its
        // previous quantity instead of jumping to an impossible one.
        return false;
    },

    _cbGuardFmt(value) {
        return Number.isInteger(value) ? String(value) : value.toFixed(2);
    },
});
