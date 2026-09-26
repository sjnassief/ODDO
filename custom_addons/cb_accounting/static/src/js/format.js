/** @odoo-module **/
/**
 * Cell formatting for the report grid.
 *
 * Accounting-specific rules that differ from the analytics dashboard:
 *
 * * **No abbreviation.** A Trial Balance that shows "1.2M" is useless — the
 *   accountant is checking that it *balances*. Every figure is full precision.
 * * **Zero prints blank.** The server marks a rounded-to-zero cell with
 *   `blank: true`; a page of "0.00" buries the numbers that matter.
 * * **Negatives in parentheses.** The convention every accountant reads
 *   faster than a minus sign.
 */

import { formatFloat } from "@web/views/fields/formatters";
import { getCurrency } from "@web/core/currency";

/**
 * Resolve the currency symbol and its side.
 *
 * `session.currencies` cannot be read directly: `@web/core/currency` deletes
 * it at import time so every consumer goes through `getCurrency`.
 */
function currencyInfo(meta) {
    if (meta && meta.currency_symbol !== undefined) {
        return {
            symbol: meta.currency_symbol || "",
            after: meta.currency_position !== "before",
        };
    }
    const entry = meta && meta.currency_id ? getCurrency(meta.currency_id) : null;
    return { symbol: entry ? entry.symbol : "", after: entry ? entry.position === "after" : true };
}

/** Render one cell dict as produced by the server's `_cell()`. */
export function formatCell(cell, meta) {
    if (!cell) {
        return "";
    }
    const { value, unit } = cell;
    if (value === null || value === undefined || value === "") {
        return "";
    }
    if (unit === "text") {
        return String(value);
    }
    if (unit === "date") {
        return String(value);
    }
    if (unit === "percent") {
        return `${formatFloat(Number(value), { digits: [false, 1] })}%`;
    }
    if (cell.blank) {
        return "";
    }

    const num = Number(value) || 0;
    const body = formatFloat(Math.abs(num), { digits: [false, 2] });
    const { symbol, after } = currencyInfo(meta);
    const money = symbol ? (after ? `${body} ${symbol}` : `${symbol} ${body}`) : body;
    return num < 0 ? `(${money})` : money;
}

/** Extra class for a cell, so negatives can be coloured without re-parsing. */
export function cellClass(cell) {
    if (!cell || cell.value === null || cell.value === undefined || cell.blank) {
        return "";
    }
    if (cell.unit === "text" || cell.unit === "date") {
        return "cb-acc-cell--text";
    }
    return Number(cell.value) < 0 ? "cb-acc-cell--negative" : "";
}
