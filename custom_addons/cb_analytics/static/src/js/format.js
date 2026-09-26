/** @odoo-module **/
/**
 * Number formatting shared by the cards, tables and charts.
 *
 * Kept in one place so a figure reads identically wherever it appears — a KPI
 * card showing "1.2M" next to a table showing "1,234,567.00" for the same
 * number destroys trust in the dashboard.
 */

import { formatFloat, formatInteger } from "@web/views/fields/formatters";
import { getCurrency } from "@web/core/currency";

/** CareerBook brand palette (BrandBook 3.2), ordered for categorical charts. */
export const CB_PALETTE = [
    "#002244", // navy   — primary
    "#00BFA5", // teal   — accent
    "#4A90D9", // blue
    "#F5A623", // amber
    "#7B61FF", // violet
    "#E5556E", // rose
    "#2FAE6B", // green
    "#8C6239", // brown
    "#00838F", // cyan
    "#9E9E9E", // grey
];

/** Severity colours, matched to the insight levels emitted by the server. */
export const CB_LEVEL_COLORS = {
    danger: "#E5556E",
    warning: "#F5A623",
    success: "#2FAE6B",
    info: "#4A90D9",
};

/**
 * Shorten large amounts for axes and cards.
 *
 * Axis labels have a hard width budget; "1,234,567.00" either overlaps its
 * neighbour or forces the plot area to shrink. Full precision is still
 * available in tooltips and tables.
 */
export function humanizeNumber(value, digits = 1) {
    const num = Number(value) || 0;
    const abs = Math.abs(num);
    const sign = num < 0 ? "-" : "";
    if (abs >= 1e9) {
        return `${sign}${(abs / 1e9).toFixed(digits)}B`;
    }
    if (abs >= 1e6) {
        return `${sign}${(abs / 1e6).toFixed(digits)}M`;
    }
    if (abs >= 1e4) {
        // Below 10k the full number still fits, and rounding it looks evasive.
        return `${sign}${(abs / 1e3).toFixed(digits)}k`;
    }
    return formatFloat(num, { digits: [false, abs % 1 === 0 ? 0 : 2] });
}

/**
 * Resolve symbol/position from the dashboard's `meta`, falling back to the
 * web client's currency registry.
 *
 * `session.currencies` cannot be read directly: `@web/core/currency` deletes
 * it at import time so that every consumer goes through `getCurrency`.
 */
function currencyInfo(currency) {
    if (currency && currency.currency_symbol !== undefined) {
        return {
            symbol: currency.currency_symbol || "",
            after: currency.currency_position !== "before",
        };
    }
    const entry = currency && currency.currency_id ? getCurrency(currency.currency_id) : null;
    return { symbol: entry ? entry.symbol : "", after: entry ? entry.position === "after" : true };
}

/** Compact form, for KPI cards and chart axes. */
export function formatValue(value, unit = "currency", currency = null) {
    const num = Number(value) || 0;
    switch (unit) {
        case "integer":
            return formatInteger(Math.round(num));
        case "percent":
            return `${formatFloat(num, { digits: [false, 1] })}%`;
        case "days":
            return `${formatFloat(num, { digits: [false, 1] })}`;
        case "float":
            return formatFloat(num, { digits: [false, 2] });
        case "currency":
        default: {
            const { symbol, after } = currencyInfo(currency);
            const body = humanizeNumber(num);
            return after ? `${body} ${symbol}` : `${symbol} ${body}`;
        }
    }
}

/** Full-precision form, for table cells where the exact figure matters. */
export function formatExact(value, unit = "currency", currency = null) {
    const num = Number(value) || 0;
    if (unit === "integer") {
        return formatInteger(Math.round(num));
    }
    if (unit === "percent") {
        return `${formatFloat(num, { digits: [false, 1] })}%`;
    }
    const body = formatFloat(num, { digits: [false, 2] });
    if (unit !== "currency") {
        return body;
    }
    const { symbol, after } = currencyInfo(currency);
    return after ? `${body} ${symbol}` : `${symbol} ${body}`;
}
