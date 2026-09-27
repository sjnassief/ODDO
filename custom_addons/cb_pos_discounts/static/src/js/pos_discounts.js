/** @odoo-module **/
/**
 * CareerBook POS Cashier Discounts
 *
 * Both controls are deliberately registered on ProductScreen: the cashier can
 * use them while building a ticket, without opening a product form, settings
 * page, or any backend menu.
 */

import { Component } from "@odoo/owl";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { parseFloat as parseLocalizedFloat } from "@web/views/fields/parsers";
import { roundPrecision as round } from "@web/core/utils/numbers";
import { Order } from "@point_of_sale/app/store/models";
import { SelectionPopup } from "@point_of_sale/app/utils/input_popups/selection_popup";
import { NumberPopup } from "@point_of_sale/app/utils/input_popups/number_popup";
import { ErrorPopup } from "@point_of_sale/app/errors/popups/error_popup";
import { patch } from "@web/core/utils/patch";

function configProductId(pos) {
    const value = pos.config.cb_cashier_discount_product_id;
    return Array.isArray(value) ? value[0] : value;
}

function discountProduct(pos) {
    const productId = configProductId(pos);
    return productId && pos.db.get_product_by_id(productId);
}

function isGlobalDiscountLine(line, pos) {
    return line.get_product()?.id === configProductId(pos);
}

function isEligibleLine(line, pos) {
    const product = line.get_product();
    return Boolean(
        product &&
            !isGlobalDiscountLine(line, pos) &&
            !line.refunded_orderline_id &&
            !line.is_reward_line &&
            line.get_quantity() > 0 &&
            line.get_price_with_tax_before_discount() > 0 &&
            (!pos.config.tip_product_id || product.id !== pos.config.tip_product_id[0])
    );
}

function clampPercentage(value) {
    return Math.max(0, Math.min(100, value));
}

async function askDiscountValue(popup, scope, currencySymbol) {
    const { confirmed: typeConfirmed, payload: type } = await popup.add(SelectionPopup, {
        title: scope === "order" ? _t("Order discount") : _t("Product discount"),
        list: [
            {
                id: "percentage",
                label: _t("Percentage"),
                description: _t("Reduce by a percentage"),
                item: "percentage",
            },
            {
                id: "amount",
                label: _t("Fixed amount"),
                description: _t("Reduce by a monetary amount"),
                item: "amount",
            },
        ],
    });
    if (!typeConfirmed) {
        return null;
    }

    const { confirmed, payload } = await popup.add(NumberPopup, {
        title: type === "percentage" ? _t("Discount percentage") : _t("Discount amount"),
        inputSuffix: type === "percentage" ? "%" : currencySymbol || "",
        isInputSelected: true,
        nbrDecimal: 2,
    });
    if (!confirmed) {
        return null;
    }

    const value = parseLocalizedFloat(payload);
    if (!Number.isFinite(value) || value < 0) {
        return { error: _t("Enter a valid positive discount value.") };
    }
    return { type, value };
}

class CashierDiscountButton extends Component {
    setup() {
        this.pos = usePos();
        this.popup = useService("popup");
    }

    get order() {
        return this.pos.get_order();
    }

    get currencySymbol() {
        return this.pos.currency?.symbol || "";
    }

    showError(body) {
        return this.popup.add(ErrorPopup, {
            title: _t("Discount unavailable"),
            body,
        });
    }
}

export class CashierOrderDiscountButton extends CashierDiscountButton {
    static template = "cb_pos_discounts.OrderDiscountButton";

    async click() {
        const product = discountProduct(this.pos);
        const order = this.order;
        if (!product || !order) {
            return this.showError(_t("The POS discount helper is not ready. Reload the Point of Sale."));
        }

        const answer = await askDiscountValue(this.popup, "order", this.currencySymbol);
        if (!answer) {
            return;
        }
        if (answer.error) {
            return this.showError(answer.error);
        }

        // Replacing an order discount is intentional: a cashier can correct a
        // previous value without stacking hidden negative lines.
        this.removeExistingDiscounts(order, product);
        const lines = order.get_orderlines().filter((line) => isEligibleLine(line, this.pos));
        const total = lines.reduce((sum, line) => sum + line.get_price_with_tax(), 0);
        if (total <= 0) {
            return this.showError(_t("Add a sellable product before applying an order discount."));
        }

        const percentage = clampPercentage(
            answer.type === "percentage" ? answer.value : (answer.value / total) * 100
        );
        if (!percentage) {
            return;
        }
        await this.applyByTaxGroup(order, product, lines, percentage);
    }

    removeExistingDiscounts(order, product) {
        for (const line of [...order.get_orderlines()]) {
            if (line.get_product()?.id === product.id) {
                order._unlinkOrderline(line);
            }
        }
    }

    async applyByTaxGroup(order, product, lines, percentage) {
        const groups = {};
        for (const line of lines) {
            const taxIds = line
                ._getProductTaxesAfterFiscalPosition()
                .map((tax) => tax.id)
                .join(",");
            (groups[taxIds] ||= []).push(line);
        }

        // One negative line per tax group lets Odoo calculate the tax credit
        // correctly. For a fixed amount we first turn it into a percentage of
        // the gross ticket, which guarantees the customer-facing total drops
        // by the requested amount even when the ticket has mixed tax rates.
        for (const [taxKey, groupLines] of Object.entries(groups)) {
            const taxIds = taxKey ? taxKey.split(",").map(Number) : [];
            const base = order.calculate_base_amount(taxIds, groupLines);
            const amount = (-percentage / 100) * base;
            if (amount >= 0) {
                continue;
            }
            await order.add_product(product, {
                price: amount,
                lst_price: amount,
                tax_ids: taxIds,
                merge: false,
                extras: { price_type: "automatic" },
            });
        }
    }
}

export class CashierLineDiscountButton extends CashierDiscountButton {
    static template = "cb_pos_discounts.LineDiscountButton";

    async click() {
        const line = this.order?.get_selected_orderline();
        if (!line || !isEligibleLine(line, this.pos)) {
            return this.showError(_t("Select a sellable product line first."));
        }

        const answer = await askDiscountValue(this.popup, "line", this.currencySymbol);
        if (!answer) {
            return;
        }
        if (answer.error) {
            return this.showError(answer.error);
        }

        const grossBeforeDiscount = line.get_price_with_tax_before_discount();
        if (grossBeforeDiscount <= 0) {
            return this.showError(_t("This product line cannot receive a discount."));
        }

        const percentage = clampPercentage(
            answer.type === "percentage" ? answer.value : (answer.value / grossBeforeDiscount) * 100
        );
        line.set_discount(percentage);
    }
}

ProductScreen.addControlButton({
    component: CashierOrderDiscountButton,
    condition() {
        const order = this.pos.get_order();
        return Boolean(
            discountProduct(this.pos) &&
                order?.get_orderlines().some((line) => isEligibleLine(line, this.pos))
        );
    },
});

ProductScreen.addControlButton({
    component: CashierLineDiscountButton,
    condition() {
        const line = this.pos.get_order()?.get_selected_orderline();
        return Boolean(line && isEligibleLine(line, this.pos));
    },
});

// Include the negative, tax-aware global-discount line in the receipt's
// existing "Discounts" total. Direct item discounts continue to use Odoo's
// native percentage field and are already included by super().
patch(Order.prototype, {
    get_total_discount() {
        const directDiscount = super.get_total_discount(...arguments);
        const globalDiscount = this.get_orderlines()
            .filter((line) => isGlobalDiscountLine(line, this.pos))
            .reduce((sum, line) => sum - line.get_display_price(), 0);
        return round(directDiscount + globalDiscount, this.pos.currency.rounding);
    },
});
