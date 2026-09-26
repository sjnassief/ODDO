# `cb_analytics` — CareerBook Business Analytics

One decision-grade dashboard across sales, customers, products, purchasing,
suppliers, inventory, finance and POS.

**Menu:** Analytics → Dashboard · **Model:** `cb.analytics` (abstract,
read-only) · **Depends:** `web`, `account`

---

## What it answers

| Tab | Questions it settles |
|---|---|
| **Overview** | Are we up or down, who do we depend on, what needs attention today |
| **Sales** | Revenue trend, largest invoices, who sells, which team, which category, which weekday |
| **Products** | What sells by money *and* by units, what we actually make money on, what loses money |
| **Customers** | Top customers, concentration risk, new vs returning, who pays late, who went quiet, receivable ageing |
| **Purchasing** | Spend trend, top suppliers, single-source risk, most bought products, payable ageing, late receipts |
| **Inventory** | Stock value, dead stock, negative stock, what to reorder, fastest movers |
| **Finance** | Revenue vs cost vs margin, collection rate, days-to-pay, overdue exposure |
| **POS** | Takings by day and hour, top cashiers, top till products, payment mix |

Every table row is clickable and opens the underlying records with the same
period applied — the figures can be verified, not just trusted.

### The Insights feed

The Overview tab runs eleven checks a good analyst would run anyway and states
the finding in one sentence with the number that triggered it: revenue swing
>15%, single-customer dependence >35%, HHI concentration, 90-day overdue
balances, products sold below cost, top-3 product dependence, stalled
acquisition, dormant customers, dead stock, negative stock, single-supplier
spend >50%, and slow collection. Each insight is a pure function of figures
already computed for the charts, so the feed can never disagree with them.

---

## Measurement decisions (read before disputing a number)

**Revenue is invoice-based.** Net of *posted* customer invoices minus credit
notes (`account.move` / `account.move.line`), never quotations. This is what
makes the dashboard reconcile with the general ledger.

**Everything is in company currency.** Amounts come from the stored
`balance` and `amount_residual` columns, which Odoo maintains in company
currency, so multi-currency databases aggregate correctly. Per-document
`amount_total` is avoided for money maths (the one exception, purchase order
committed value, is divided by the stored `currency_rate`).

**Margin is an estimate.** Odoo does not store the cost at the moment of sale
unless anglo-saxon COGS entries are enabled, so margin uses the product's
*current* `standard_price`. The UI labels it "at current product cost". Stock
valuation on the Inventory tab is the same estimate, and is **not** the
accounting stock valuation.

**Ageing is a snapshot, not a period.** Receivable and payable ageing are "what
is owed right now", deliberately unfiltered by the selected dates — restricting
open debt to invoices raised last month would understate exposure.

**Collection rate is period-of-issue.** It measures how much of the invoices
*raised in the period* has since been settled, so a recent month legitimately
shows a lower rate. That is the payment-term lag, not a collections failure.

**POS breaks the invoice rule, on purpose.** Most POS receipts are never
invoiced, so POS is measured on `pos.order`. The tab says so on screen.

**Comparison is the preceding window of equal length.** The only comparison
that is honest for an arbitrary custom range. For year-on-year, use the
`Last year` preset.

**Growth from zero shows a dash.** Reporting "+∞%" or a fabricated "+100%"
would both mislead.

---

## Security

Two groups under **Business Analytics**: *Viewer* and *Manager*. Accounting
advisers (`account.group_account_manager`) get Viewer automatically.

> **Aggregates are computed in raw SQL, which bypasses `ir.rule`.** Granting
> these groups is an explicit statement that the user may see company-wide
> figures. `get_dashboard_data` re-checks the group on every call, because it
> is a public RPC endpoint and the menu restriction alone would not stop a
> crafted request. Queries are still constrained to the companies in the
> user's company switcher.

Client input is never trusted: dates are parsed, the row limit is clamped to
3–100, and the section name is whitelisted — all three reach SQL.

---

## Performance

* **Aggregation happens in PostgreSQL.** No section instantiates a recordset
  to sum it; a "top customers" list on two million journal items issues one
  `GROUP BY`.
* **One tab per round-trip**, cached client-side and invalidated when filters
  change. The Overview must paint fast and most sessions never open Inventory.
* Product/partner *names* are resolved through the ORM in a single `browse`,
  so translated names and `_compute_display_name` overrides are honoured —
  a raw join on `name` would return the wrong language.
* Trend granularity auto-selects day / week / month to keep charts at roughly
  7–60 points.

---

## Graceful degradation

The module depends only on `account`. Purchasing, Inventory and POS tabs are
**hidden** — not shown empty — when `purchase`, `stock` or `point_of_sale` is
absent. An empty Suppliers tab reads as "this business has no suppliers",
which is a different and wrong message. Model presence is checked with
`to_regclass` as well as `in self.env`, because mid-upgrade a model can be
registered before its table exists.

---

## Layout

```
models/
  cb_analytics.py            core: options, period maths, SQL helpers, KPI strip
  cb_analytics_sales.py      Sales + Products tabs
  cb_analytics_customers.py  Customers tab, ageing, days-to-pay, concentration
  cb_analytics_purchase.py   Purchasing tab
  cb_analytics_inventory.py  Inventory tab
  cb_analytics_finance.py    Finance + POS tabs
  cb_analytics_overview.py   Overview tab + the insight engine
static/src/js/
  dashboard.js               client action, filters, drill-through
  chart.js                   Chart.js wrapper (lifecycle + brand styling)
  format.js                  shared number/currency formatting + palette
i18n/ar.po                   full Arabic translation (254 terms)
```

Each section file extends the same `cb.analytics` abstract model via
`_inherit`, so the tabs are separable without a model per tab.

---

## Installation

Settings → Apps → *Update Apps List* → search "Business Analytics" → Install.
For a new database it is already in `ODOO_INIT_MODULES` in `render.yaml`.

Nothing is stored: the model is abstract and every figure is derived live, so
there is no aggregate table to fall out of sync with the ledger and no
migration when history is corrected.
