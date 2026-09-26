/** @odoo-module **/
/**
 * CareerBook Accounting — financial report client action.
 *
 * One component renders all nine reports. That is possible because the server
 * returns a uniform `{columns, lines}` shape; the report key only changes
 * which filters are offered (comparison, hierarchy, folding) and which
 * builder ran on the server.
 *
 * State that must survive a drill-through and the browser's back button lives
 * in the URL-less action state rather than in component fields, so returning
 * from an invoice lands on the same period with the same rows unfolded.
 */

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { download } from "@web/core/network/download";
import { cellClass, formatCell } from "./format";

const PRESETS = [
    { key: "this_month", label: _t("This Month") },
    { key: "last_month", label: _t("Last Month") },
    { key: "this_quarter", label: _t("This Quarter") },
    { key: "last_quarter", label: _t("Last Quarter") },
    { key: "year_to_date", label: _t("Year to Date") },
    { key: "this_year", label: _t("This Fiscal Year") },
    { key: "last_year", label: _t("Last Fiscal Year") },
    { key: "custom", label: _t("Custom") },
];

const COMPARISONS = [
    { key: "none", label: _t("No comparison") },
    { key: "previous_period", label: _t("Previous period") },
    { key: "previous_year", label: _t("Same period last year") },
];

export class CbAccountingReport extends Component {
    static template = "cb_accounting.Report";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.dialog = useService("dialog");

        this.presets = PRESETS;
        this.comparisons = COMPARISONS;
        this.formatCell = formatCell;
        this.cellClass = cellClass;

        const params = this.props.action.params || this.props.action.context || {};

        this.state = useState({
            loading: true,
            error: null,
            exporting: false,
            showFilters: false,
            data: null,
            journals: [],
            options: {
                report: params.report_id || "balance_sheet",
                preset: "this_month",
                date_from: "",
                date_to: "",
                comparison: "none",
                comparison_count: 1,
                all_entries: false,
                journal_ids: [],
                hierarchy: true,
                unfold_all: false,
                // A Set would be cleaner, but Owl's reactivity tracks plain
                // arrays and objects; a Set mutation would not re-render.
                unfolded: [],
                hide_zero: true,
            },
        });

        onWillStart(async () => {
            const filters = await this.orm.call("cb.account.report", "get_filter_data", []);
            this.state.journals = filters.journals || [];
            await this.load();
        });
    }

    // ------------------------------------------------------------------
    // Loading
    // ------------------------------------------------------------------
    async load() {
        this.state.loading = true;
        this.state.error = null;
        try {
            const data = await this.orm.call("cb.account.report", "get_report", [
                this.payload(),
            ]);
            this.state.data = data;
            // The server is the authority on the effective dates: a preset
            // resolves server-side against the company's fiscal year, so the
            // date inputs must echo what it decided, not what we guessed.
            this.state.options.date_from = data.options.date_from;
            this.state.options.date_to = data.options.date_to;
            this.state.options.report = data.options.report;
        } catch (error) {
            this.state.error =
                (error && error.data && error.data.message) ||
                (error && error.message) ||
                _t("The report could not be loaded.");
        } finally {
            this.state.loading = false;
        }
    }

    /** Plain JSON copy of the options — proxies do not survive RPC. */
    payload() {
        const o = this.state.options;
        return {
            report: o.report,
            preset: o.preset,
            date_from: o.date_from,
            date_to: o.date_to,
            comparison: o.comparison,
            comparison_count: o.comparison_count,
            all_entries: o.all_entries,
            journal_ids: [...o.journal_ids],
            hierarchy: o.hierarchy,
            unfold_all: o.unfold_all,
            unfolded: [...o.unfolded],
            hide_zero: o.hide_zero,
        };
    }

    get report() {
        return (this.state.data && this.state.data.report) || {};
    }

    get meta() {
        return (this.state.data && this.state.data.meta) || {};
    }

    get columns() {
        return (this.state.data && this.state.data.columns) || [];
    }

    /**
     * Rows to paint.
     *
     * Children of a folded parent are filtered here rather than on the server
     * so that collapsing a group is instant — the server already returned the
     * detail when the group was opened.
     */
    get lines() {
        if (!this.state.data) {
            return [];
        }
        const open = new Set(this.state.options.unfolded);
        return this.state.data.lines.filter(
            (line) =>
                !line.parent_id || this.state.options.unfold_all || open.has(line.parent_id)
        );
    }

    get availableReports() {
        return (this.state.data && this.state.data.available_reports) || [];
    }

    /**
     * Whole-sentence strings, built here rather than assembled from text
     * fragments in the template — a translator handed "Amounts in" and
     * "(company currency)." separately cannot produce correct Arabic.
     */
    get emptyHint() {
        if (this.state.options.all_entries) {
            return _t("Widen the date range, or clear the journal filter.");
        }
        return _t(
            "Widen the date range, or clear the journal filter. Unposted entries are " +
                "excluded — tick 'Draft entries' to include them."
        );
    }

    get footnote() {
        return _t(
            "Amounts are in %(currency)s (company currency). Detail rows are capped at " +
                "%(limit)s per group. Click any row to drill through to the underlying entries.",
            { currency: this.meta.currency_symbol || "", limit: this.meta.max_detail_lines || 0 }
        );
    }

    // ------------------------------------------------------------------
    // Filters
    // ------------------------------------------------------------------
    async setReport(key) {
        if (key === this.state.options.report) {
            return;
        }
        this.state.options.report = key;
        // Folding is per-report: line ids from a Trial Balance mean nothing
        // in an Aged Payable, and stale ids would leave phantom open rows.
        this.state.options.unfolded = [];
        this.state.options.unfold_all = false;
        await this.load();
    }

    async setPreset(preset) {
        this.state.options.preset = preset;
        if (preset !== "custom") {
            await this.load();
        }
    }

    async onDateChange(field, ev) {
        this.state.options[field] = ev.target.value;
        this.state.options.preset = "custom";
        if (this.state.options.date_from && this.state.options.date_to) {
            await this.load();
        }
    }

    async setComparison(ev) {
        this.state.options.comparison = ev.target.value;
        await this.load();
    }

    async setComparisonCount(ev) {
        this.state.options.comparison_count = Number(ev.target.value) || 1;
        await this.load();
    }

    async toggleOption(name) {
        this.state.options[name] = !this.state.options[name];
        if (name === "unfold_all") {
            this.state.options.unfolded = [];
        }
        await this.load();
    }

    async toggleJournal(journalId) {
        const list = this.state.options.journal_ids;
        const index = list.indexOf(journalId);
        if (index === -1) {
            list.push(journalId);
        } else {
            list.splice(index, 1);
        }
        await this.load();
    }

    isJournalSelected(journalId) {
        return this.state.options.journal_ids.includes(journalId);
    }

    get journalSummary() {
        const count = this.state.options.journal_ids.length;
        return count ? _t("%s selected", count) : _t("All journals");
    }

    // ------------------------------------------------------------------
    // Folding
    // ------------------------------------------------------------------
    async toggleLine(line) {
        if (!line.unfoldable) {
            return;
        }
        const list = this.state.options.unfolded;
        const index = list.indexOf(line.id);
        if (index === -1) {
            list.push(line.id);
            // Opening needs a round trip: detail rows are fetched lazily so a
            // General Ledger over 400 accounts does not ship every journal
            // item on first paint.
            await this.load();
        } else {
            list.splice(index, 1);
        }
    }

    isUnfolded(line) {
        return this.state.options.unfold_all || this.state.options.unfolded.includes(line.id);
    }

    // ------------------------------------------------------------------
    // Drill-through
    // ------------------------------------------------------------------
    hasDrill(line) {
        return Boolean(line.domain || (line.model && line.res_id));
    }

    async openLine(line, ev) {
        if (ev) {
            ev.stopPropagation();
        }
        if (!this.hasDrill(line)) {
            return;
        }
        try {
            // A line carrying a domain drills to the journal items behind the
            // figure; one carrying only a record drills to that record. The
            // domain wins, because "show me what makes up this number" is the
            // question a report figure actually raises.
            const action = line.domain
                ? await this.orm.call("cb.account.report", "action_open_lines", [
                      line.domain,
                      line.name,
                  ])
                : await this.orm.call("cb.account.report", "action_open_record", [
                      line.model,
                      line.res_id,
                      line.name,
                  ]);
            await this.action.doAction(action);
        } catch (error) {
            this.notification.add(
                (error && error.data && error.data.message) || _t("Cannot open this record."),
                { type: "danger" }
            );
        }
    }

    // ------------------------------------------------------------------
    // Quick actions
    // ------------------------------------------------------------------
    async runAction(method, args = []) {
        try {
            const action = await this.orm.call("cb.account.report", method, args);
            if (action && action.type) {
                await this.action.doAction(action);
            }
        } catch (error) {
            this.notification.add(
                (error && error.data && error.data.message) || _t("Action failed."),
                { type: "danger" }
            );
        }
    }

    newEntry() {
        return this.runAction("action_new_entry");
    }

    newInvoice() {
        return this.runAction("action_new_invoice", ["out_invoice"]);
    }

    newBill() {
        return this.runAction("action_new_invoice", ["in_invoice"]);
    }

    registerPayment() {
        return this.runAction("action_register_payment");
    }

    reconcile() {
        const type =
            this.state.options.report === "aged_payable"
                ? "liability_payable"
                : "asset_receivable";
        return this.runAction("action_open_unreconciled", [type]);
    }

    async lockPeriod() {
        const date = this.state.options.date_to;
        if (!date) {
            return;
        }
        // Locking is irreversible from here by design (the server refuses to
        // move a lock backwards), so it gets an explicit confirmation rather
        // than a one-click toolbar button.
        const confirmed = window.confirm(
            _t(
                "Lock all accounting entries up to and including %s? " +
                    "Nothing dated on or before that day can be changed afterwards.",
                date
            )
        );
        if (!confirmed) {
            return;
        }
        try {
            await this.orm.call("cb.account.report", "action_lock_period", [date, "fiscalyear"]);
            this.notification.add(_t("Period locked up to %s.", date), { type: "success" });
            await this.load();
        } catch (error) {
            this.notification.add(
                (error && error.data && error.data.message) || _t("Could not lock the period."),
                { type: "danger" }
            );
        }
    }

    // ------------------------------------------------------------------
    // Export
    // ------------------------------------------------------------------
    async exportAs(fileType) {
        if (this.state.exporting) {
            return;
        }
        this.state.exporting = true;
        try {
            // `download` posts a form, so the session cookie and CSRF token
            // travel normally and the options payload is not length-capped
            // the way a GET query string would be.
            await download({
                url: `/cb_accounting/export/${fileType}`,
                data: { options: JSON.stringify(this.payload()) },
            });
        } catch (error) {
            this.notification.add(
                (error && error.data && error.data.message) || _t("Export failed."),
                { type: "danger" }
            );
        } finally {
            this.state.exporting = false;
        }
    }

    exportXlsx() {
        return this.exportAs("xlsx");
    }

    exportPdf() {
        return this.exportAs("pdf");
    }

    print() {
        window.print();
    }
}

registry.category("actions").add("cb_accounting_report", CbAccountingReport);
