/** @odoo-module **/
/**
 * CareerBook Business Analytics — client action.
 *
 * Structure: a persistent header (period picker + KPI strip) over a swappable
 * tab body. Each tab is fetched on demand and cached, because the Overview
 * must paint quickly and most sessions never open Inventory.
 */

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { CbChart } from "./chart";
import { CB_PALETTE, formatExact, formatValue } from "./format";

/** Tab definitions. `key` must match a `_cb_section_*` method on the server. */
const TABS = [
    { key: "overview", label: _t("Overview"), icon: "fa-dashboard" },
    { key: "sales", label: _t("Sales"), icon: "fa-line-chart" },
    { key: "products", label: _t("Products"), icon: "fa-cube" },
    { key: "customers", label: _t("Customers"), icon: "fa-users" },
    { key: "purchasing", label: _t("Purchasing"), icon: "fa-truck" },
    { key: "inventory", label: _t("Inventory"), icon: "fa-cubes" },
    { key: "finance", label: _t("Finance"), icon: "fa-money" },
    { key: "pos", label: _t("Point of Sale"), icon: "fa-shopping-basket" },
];

const PRESETS = [
    { key: "today", label: _t("Today") },
    { key: "last_7", label: _t("Last 7 days") },
    { key: "last_30", label: _t("Last 30 days") },
    { key: "this_month", label: _t("This month") },
    { key: "last_month", label: _t("Last month") },
    { key: "this_quarter", label: _t("This quarter") },
    { key: "this_year", label: _t("This year") },
    { key: "last_year", label: _t("Last year") },
    { key: "custom", label: _t("Custom range") },
];

export class CbAnalyticsDashboard extends Component {
    static template = "cb_analytics.Dashboard";
    static components = { CbChart };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this.tabs = TABS;
        this.presets = PRESETS;

        this.state = useState({
            loading: true,
            error: null,
            section: "overview",
            preset: "this_month",
            dateFrom: "",
            dateTo: "",
            compare: true,
            limit: 10,
            meta: null,
            kpis: [],
            // section key -> payload. Cleared whenever the filters change,
            // since every cached tab is then stale.
            cache: {},
        });

        onWillStart(() => this.load());
    }

    // ==================================================================
    // Data
    // ==================================================================
    get data() {
        return this.state.cache[this.state.section] || {};
    }

    /**
     * A tab switch changes `section` before its RPC has returned. Keep the
     * previous tab's cache out of the new tab's template until that request
     * completes; otherwise Owl evaluates expressions such as
     * `data.valuation.total_value` against the temporary empty object.
     */
    get sectionReady() {
        const data = this.state.cache[this.state.section];
        return Boolean(data && Object.keys(data).length);
    }

    get currency() {
        return this.state.meta || {};
    }

    get meta() {
        return this.state.meta || {};
    }

    /**
     * Hand the user over to the Accounting app.
     *
     * The Finance tab deliberately stops at the summary: statements,
     * ledgers, ageing and the editable entries behind them belong to one
     * app that owns the books, not to a read-only dashboard.
     */
    async openAccounting() {
        try {
            await this.action.doAction("cb_accounting.action_report_profit_and_loss");
        } catch {
            this.notification.add(_t("The Accounting app is not installed."), {
                type: "warning",
            });
        }
    }

    get visibleTabs() {
        const available = (this.state.meta && this.state.meta.available) || {};
        // Before the first response nothing is known; show the always-present
        // tabs rather than an empty bar that then jumps.
        return this.tabs.filter((tab) =>
            this.state.meta ? available[tab.key] : ["overview", "sales", "products", "customers", "finance"].includes(tab.key)
        );
    }

    async load({ force = false } = {}) {
        const section = this.state.section;
        if (!force && this.state.cache[section]) {
            return;
        }
        this.state.loading = true;
        this.state.error = null;
        try {
            const result = await this.orm.call("cb.analytics", "get_dashboard_data", [
                {
                    section,
                    preset: this.state.preset,
                    date_from: this.state.dateFrom || undefined,
                    date_to: this.state.dateTo || undefined,
                    compare: this.state.compare,
                    limit: this.state.limit,
                },
            ]);
            this.state.meta = result.meta;
            this.state.kpis = result.kpis;
            this.state.cache[section] = result.data;
            // The server resolves presets into concrete dates; echoing them
            // back keeps the custom-range inputs in sync with what was used.
            this.state.dateFrom = result.options.date_from;
            this.state.dateTo = result.options.date_to;
        } catch (error) {
            this.state.error =
                (error && error.data && error.data.message) ||
                _t("The analytics data could not be loaded.");
        } finally {
            this.state.loading = false;
        }
    }

    invalidate() {
        this.state.cache = {};
        return this.load({ force: true });
    }

    // ==================================================================
    // Filters
    // ==================================================================
    async selectTab(key) {
        this.state.section = key;
        await this.load();
    }

    async selectPreset(key) {
        this.state.preset = key;
        if (key !== "custom") {
            await this.invalidate();
        }
    }

    async applyCustomRange() {
        if (!this.state.dateFrom || !this.state.dateTo) {
            this.notification.add(_t("Pick both a start and an end date."), {
                type: "warning",
            });
            return;
        }
        this.state.preset = "custom";
        await this.invalidate();
    }

    async toggleCompare() {
        this.state.compare = !this.state.compare;
        await this.invalidate();
    }

    async setLimit(event) {
        this.state.limit = Number(event.target.value) || 10;
        await this.invalidate();
    }

    // ==================================================================
    // Drill-through
    // ==================================================================
    /**
     * Open the records behind a figure.
     *
     * A dashboard that cannot be interrogated is a poster. Every table row
     * links to the list it summarises, with the same period applied, so the
     * user can verify a number instead of trusting it.
     */
    openRecords(model, domain, name, viewMode = "list,form") {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            domain,
            views: viewMode.split(",").map((mode) => [false, mode]),
            target: "current",
            context: { create: false },
        });
    }

    openRecord(model, resId, name) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            res_id: resId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    /** Period clause reused by every drill-through on invoices. */
    get invoiceDateDomain() {
        return [
            ["invoice_date", ">=", this.state.dateFrom],
            ["invoice_date", "<=", this.state.dateTo],
            ["state", "=", "posted"],
        ];
    }

    openCustomerInvoices(partnerId, partnerName) {
        this.openRecords(
            "account.move",
            [
                ...this.invoiceDateDomain,
                ["move_type", "in", ["out_invoice", "out_refund"]],
                ["partner_id", "=", partnerId],
            ],
            _t("Invoices — %s", partnerName)
        );
    }

    openSupplierBills(partnerId, partnerName) {
        this.openRecords(
            "account.move",
            [
                ...this.invoiceDateDomain,
                ["move_type", "in", ["in_invoice", "in_refund"]],
                ["partner_id", "=", partnerId],
            ],
            _t("Bills — %s", partnerName)
        );
    }

    openProduct(productId, productName) {
        this.openRecord("product.product", productId, productName);
    }

    openInvoice(moveId, moveName) {
        this.openRecord("account.move", moveId, moveName);
    }

    openOverdue() {
        this.openRecords(
            "account.move",
            [
                ["move_type", "=", "out_invoice"],
                ["state", "=", "posted"],
                ["payment_state", "in", ["not_paid", "partial"]],
                ["invoice_date_due", "<", this.state.meta.today],
            ],
            _t("Overdue Invoices")
        );
    }

    // ==================================================================
    // Formatting (delegated so templates stay declarative)
    // ==================================================================
    fmt(value, unit = "currency") {
        return formatValue(value, unit, this.currency);
    }

    fmtExact(value, unit = "currency") {
        return formatExact(value, unit, this.currency);
    }

    fmtDelta(delta) {
        if (delta === null || delta === undefined) {
            return "—";
        }
        const sign = delta > 0 ? "+" : "";
        return `${sign}${delta.toFixed(1)}%`;
    }

    /**
     * Green/red for a delta, honouring the KPI's direction.
     *
     * Rising revenue is good; rising overdue debt is not. The server tags each
     * KPI with `better`, so the colour is never guessed from the sign alone.
     */
    deltaClass(kpi) {
        if (kpi.delta === null || kpi.delta === undefined || kpi.delta === 0) {
            return "cb-delta-flat";
        }
        const rising = kpi.delta > 0;
        const good = kpi.better === "down" ? !rising : rising;
        return good ? "cb-delta-up" : "cb-delta-down";
    }

    color(index) {
        return CB_PALETTE[index % CB_PALETTE.length];
    }

    /** Width of an inline bar in a ranked table, relative to the top row. */
    barWidth(value, rows, key) {
        const max = Math.max(...rows.map((r) => Math.abs(r[key] || 0)), 0);
        if (!max) {
            return 0;
        }
        return Math.round((Math.abs(value || 0) / max) * 100);
    }

    // ==================================================================
    // Chart adapters — shape server payloads for <CbChart/>
    // ==================================================================
    trendChart(trend, key, label, options = {}) {
        const current = (trend && trend.current) || trend || [];
        const datasets = [
            {
                label,
                data: current.map((p) => p[key]),
                color: options.color || CB_PALETTE[0],
            },
        ];
        if (trend && trend.previous && trend.previous.length) {
            datasets.push({
                label: _t("Previous period"),
                data: trend.previous.map((p) => p[key]),
                color: CB_PALETTE[9],
                dashed: true,
                fill: false,
            });
        }
        return { labels: current.map((p) => p.label), datasets };
    }

    /** Two named measures over the same buckets (revenue vs spend). */
    dualChart(series, specs) {
        return {
            labels: series.map((p) => p.label),
            datasets: specs.map((spec, index) => ({
                label: spec.label,
                data: series.map((p) => p[spec.key]),
                color: spec.color || CB_PALETTE[index],
                fill: false,
            })),
        };
    }

    /** Ranked rows -> a single-series categorical chart. */
    rankChart(rows, labelKey, valueKey, label) {
        return {
            labels: rows.map((r) => r[labelKey]),
            datasets: [{ label, data: rows.map((r) => r[valueKey]) }],
        };
    }

    hasRows(rows) {
        return Array.isArray(rows) && rows.length > 0;
    }
}

registry.category("actions").add("cb_analytics_dashboard", CbAnalyticsDashboard);
