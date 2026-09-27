/** @odoo-module **/
/**
 * CareerBook Stock Guard — Point of Sale
 * =====================================
 *
 * The immediate browser check gives the cashier feedback at the keypad.  The
 * matching Python constraint is still authoritative when an offline order is
 * eventually synchronised.
 */

import { Order, Orderline } from "@point_of_sale/app/store/models";
import { PosStore } from "@point_of_sale/app/store/pos_store";
import { ErrorPopup } from "@point_of_sale/app/errors/popups/error_popup";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

function asQuantity(value) {
    if (typeof value === "number") {
        return value;
    }
    const parsed = parseFloat(value || 0);
    return Number.isFinite(parsed) ? parsed : 0;
}

patch(PosStore.prototype, {
    /** Settings are injected into the standard pos.config payload by Python. */
    _cbGuardSettings() {
        return this.config?.cb_stock_guard_settings || { enabled: false };
    },

    /** Mirrors cb.stock.guard._is_tracked on the server. */
    _cbGuardTracked(product) {
        return Boolean(
            product &&
                product.type === "product" &&
                !product.cb_stock_guard_exempt
        );
    },

    /**
     * Availability from the POS loading snapshot, minus sales completed in
     * this browser since the snapshot was fetched.  Without the local ledger,
     * a cashier could sell the last five units, start a new ticket, and still
     * see the original five as available until the POS page is reloaded.
     */
    _cbGuardAvailable(product) {
        const settings = this._cbGuardSettings();
        const basis = settings.basis === "qty_available" ? "qty_available" : "free_qty";
        const available = asQuantity(product?.[basis]);
        const consumed = asQuantity(this.cb_stock_guard_consumed?.[product?.id]);
        return available - consumed;
    },

    /**
     * Reserve the quantities already placed in all currently open tickets.
     * This also stops staff from splitting the same stock over two open carts
     * in one POS browser.
     */
    _cbGuardQtyOnOpenOrders(product, excludedLine = null) {
        if (!product || !this.get_order_list) {
            return 0;
        }
        let total = 0;
        for (const order of this.get_order_list()) {
            for (const line of order.get_orderlines()) {
                if (line === excludedLine || line.refunded_orderline_id) {
                    continue;
                }
                if (line.get_product()?.id === product.id) {
                    total += Math.max(asQuantity(line.get_quantity()), 0);
                }
            }
        }
        return total;
    },

    /**
     * Test a quantity that will replace `excludedLine`'s current quantity.
     * Returns display-ready data so every input path gets the same message.
     */
    _cbGuardCheck(product, requested, excludedLine = null) {
        const settings = this._cbGuardSettings();
        const quantity = asQuantity(requested);
        if (!settings.enabled || !this._cbGuardTracked(product) || quantity <= 0) {
            return { ok: true };
        }

        const available = this._cbGuardAvailable(product);
        const siblings = this._cbGuardQtyOnOpenOrders(product, excludedLine);
        const remaining = available - siblings;
        if (quantity <= remaining + 0.00001) {
            return { ok: true };
        }
        return {
            ok: false,
            product,
            requested: quantity,
            siblings,
            remaining: Math.max(remaining, 0),
        };
    },

    /** Test a product quantity before core creates a brand-new order line. */
    _cbGuardCheckAdditional(product, quantity) {
        return this._cbGuardCheck(product, quantity, null);
    },

    _cbGuardShowShortage(check, title) {
        const uom = check.product?.uom_id?.[1] || "";
        const body = [
            _t("Not enough stock for “%s”.", check.product?.display_name || ""),
            "",
            _t("Requested: %s %s", this._cbGuardFormat(check.requested), uom),
            check.siblings
                ? _t("Already reserved in open tickets: %s %s", this._cbGuardFormat(check.siblings), uom)
                : null,
            _t("Available: %s %s", this._cbGuardFormat(check.remaining), uom),
        ]
            .filter(Boolean)
            .join("\n");
        this.env.services.popup.add(ErrorPopup, {
            title: title || _t("Insufficient Stock"),
            body,
        });
    },

    _cbGuardFormat(value) {
        return Number.isInteger(value) ? String(value) : Number(value).toFixed(2);
    },

    /** Start a fresh local ledger whenever a fresh server payload is loaded. */
    async _processData(loadedData) {
        await super._processData(...arguments);
        this.cb_stock_guard_consumed = {};
    },

    /**
     * Queued offline receipts survive a reload in IndexedDB/local storage.
     * Rebuild their reservation after core restores orders so the next ticket
     * cannot reuse units that are waiting to be synchronised.
     */
    async after_load_server_data() {
        const result = await super.after_load_server_data(...arguments);
        this._cbGuardRebuildConsumedStock();
        return result;
    },

    _cbGuardRebuildConsumedStock() {
        this.cb_stock_guard_consumed = {};
        for (const cachedOrder of this.db?.get_orders?.() || []) {
            const order = cachedOrder.data || cachedOrder;
            for (const command of order.lines || []) {
                const values = Array.isArray(command) ? command[2] || {} : command;
                const productId = Array.isArray(values.product_id)
                    ? values.product_id[0]
                    : values.product_id;
                const product = this.db.get_product_by_id(productId);
                const quantity = asQuantity(values.qty);
                if (this._cbGuardTracked(product) && quantity > 0) {
                    this.cb_stock_guard_consumed[productId] =
                        asQuantity(this.cb_stock_guard_consumed[productId]) + quantity;
                }
            }
        }
    },

    /** Reserve a completed receipt in this tab until the next full POS load. */
    _cbGuardConsumeOrder(order) {
        if (!order?.finalized || order._cbStockGuardConsumed) {
            return;
        }
        const consumed = this.cb_stock_guard_consumed || (this.cb_stock_guard_consumed = {});
        for (const line of order.get_orderlines()) {
            const product = line.get_product();
            const quantity = asQuantity(line.get_quantity());
            if (this._cbGuardTracked(product) && quantity > 0) {
                consumed[product.id] = asQuantity(consumed[product.id]) + quantity;
            }
        }
        order._cbStockGuardConsumed = true;
    },

    removeOrder(order) {
        this._cbGuardConsumeOrder(order);
        return super.removeOrder(...arguments);
    },
});

patch(Order.prototype, {
    /**
     * Core creates a new Orderline before adding it to the ticket.  Check here
     * as well as in set_quantity so an out-of-stock product never leaves a
     * zero/invalid temporary line behind after clicking a product tile or
     * scanning a barcode.
     */
    async add_product(product, options = {}) {
        const requested = asQuantity(options.quantity || 1);
        const check = this.pos._cbGuardCheckAdditional(product, requested);
        if (!check.ok) {
            if (this.pos._cbGuardSettings().level === "warn") {
                this.pos._cbGuardShowShortage(check, _t("Low Stock"));
            } else {
                this.pos._cbGuardShowShortage(check);
                return false;
            }
        }
        return super.add_product(...arguments);
    },
});

patch(Orderline.prototype, {
    /**
     * Every quantity-editing path funnels through this method: numpad,
     * barcode merge, +/- controls, and the editable quantity field.
     */
    set_quantity(quantity, keep_price) {
        const requested = asQuantity(quantity);
        const product = this.get_product();

        // Refunds use core's own max-refund protection and must not consume
        // sale stock a second time.
        if (requested > 0 && !this.refunded_orderline_id) {
            const check = this.pos._cbGuardCheck(product, requested, this);
            if (!check.ok) {
                if (this.pos._cbGuardSettings().level === "warn") {
                    this.pos._cbGuardShowShortage(check, _t("Low Stock"));
                } else {
                    this.pos._cbGuardShowShortage(check);
                    return false;
                }
            }
        }
        return super.set_quantity(quantity, keep_price);
    },
});
