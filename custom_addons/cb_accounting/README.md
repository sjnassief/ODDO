# CareerBook — Accounting (`cb_accounting`)

A standalone accounting app for Odoo 17 Community: the nine financial reports
Community does not ship, plus the entries behind them, in one place.

---

## Why this module exists

Odoo Community ships the *bookkeeping* — invoices, journal entries, taxes,
payments — but **none of the financial statements**. `account.report` in
`addons/account` is a *definition-only* model: it stores what a report looks
like, and the engine that renders it (`_get_lines`, `_expand_unfoldable_line`,
the XLSX/PDF exporters) lives in the Enterprise `account_reports` addon, which
is not in this repository. Out of the box an accountant here cannot produce a
Balance Sheet.

`cb_accounting` supplies that engine, computing every figure directly from
`account_move_line`.

---

## The reports

| Report | Basis | Notes |
| --- | --- | --- |
| **Balance Sheet** | cumulative ≤ `date_to` | Current-year earnings are split from retained earnings, per column's own fiscal year |
| **Profit and Loss** | movements in the period | Gross and net margin percentage rows |
| **Trial Balance** | period, with opening | Opening + Debit − Credit = Closing, with an explicit imbalance row |
| **General Ledger** | period | Foldable per account, down to journal items with a running balance |
| **Partner Ledger** | period | Foldable per partner |
| **Aged Receivable / Payable** | open items ≤ `date_to` | Six buckets from the due date: not due, 1–30, 31–60, 61–90, 91–120, 120+ |
| **Tax Report** | period | Net base and tax per tax, sales vs purchases, and the resulting tax payable |
| **Journal Audit** | period | Every entry per journal, foldable |

Balance Sheet and P&L additionally support **comparison columns** — previous
period or same period last year, up to four.

---

## Design decisions

### One line shape for everything

Every builder emits the same row:

```python
{'id', 'name', 'level', 'columns': [{'value', 'unit', 'blank'}],
 'unfoldable', 'unfolded', 'parent_id', 'class',
 'model', 'res_id', 'domain', 'caption'}
```

That is what lets one Owl component, one XLSX writer and one QWeb PDF template
serve all nine reports. The three renderings cannot drift apart, because there
is only one payload to disagree about.

Line ids are scoped to their parent (`partner_4_aml_91`, not `aml_91`), so an
id is unique report-wide no matter how the data is grouped — the client keys
both DOM rows and fold state on it.

### `account_move_line` is the only source

`account_move_line.date` is the reporting date (not `invoice_date`), and
`parent_state` is a **stored** related field on the line. So filtering by
period and by posted/draft needs **no join to `account_move`** — which matters,
because these queries scan the largest table in the database.

All amounts come from the stored company-currency columns (`debit`, `credit`,
`balance`, `amount_residual`), so a multi-company, multi-currency database
consolidates correctly without a single currency conversion in the report.

### Labels never come from SQL

`account.account.name`, `account.journal.name` and `account.tax.name` are
`translate=True`, which in Odoo 17 means a **JSONB column**. A raw
`SELECT a.name` returns a JSON blob and ignores the user's language. Every
label is therefore resolved through the ORM (`_account_labels`,
`_partner_labels`, `_journal_labels`) after the aggregate query returns.
`account.account.code` is a plain `Char` and *is* selected in SQL.

### Tax base via the m2m, not `tax_base_amount`

Summing `account_move_line.tax_base_amount` grouped by `tax_line_id`
double-counts any tax configured with more than one repartition line. The net
base is read instead from the ordinary lines that *carry* the tax, joined
through `account_move_line_account_tax_rel`.

### Editing is drill-through, not inline

Clicking a figure opens the real `account.move.line` list or the record's own
form. Nothing is edited inside the report grid, and the report never writes to
the ledger. Entries are created through `account.move`'s own form so the
balanced-entry constraint, lock dates, sequence and audit trail all still
apply — a report that posted entries itself would be a second, weaker write
path into the books.

The one write this module performs is `action_lock_period`, and it refuses to
move a lock date *backwards*: re-opening a closed period has audit
consequences and must be done deliberately in Settings.

### Aggregates bypass record rules

The figures are computed in SQL, so `ir.rule` does not filter them — only the
company filter from the company switcher applies. Access is therefore gated at
the RPC entry point on Odoo's own accounting groups, not merely on the menu.
Drill-through goes back through the ORM, so the detail a user can open is, if
anything, *stricter* than the total they clicked.

---

## Exports

| Format | Route | Notes |
| --- | --- | --- |
| **XLSX** | `POST /cb_accounting/export/xlsx` | Real numbers via `write_number`, so columns can be totalled in Excel. Frozen header + autofilter. |
| **PDF** | `POST /cb_accounting/export/pdf` | `_run_wkhtmltopdf`, landscape past four columns. |

Both print the active filters in the header, so a file found six months later
can still be identified. `POST` rather than a link, because the options payload
(date ranges, journal id lists, fold state) overflows a URL; the client uses
`download()` from `@web/core/network/download`, which posts a form and handles
CSRF.

---

## Safety rails

* Report key, comparison mode and preset are **whitelisted**; anything else
  falls back to a default.
* `comparison_count` clamped to 1–4, `unfolded` capped at 200 ids.
* Journal ids are re-read through the ORM and filtered to the user's companies
  before reaching a `WHERE` clause.
* A reversed custom range is swapped, not passed through.
* Detail rows are capped at `MAX_DETAIL_LINES = 5000` per report, with a
  visible warning row when the cap bites.
* `off_balance` accounts are excluded from every statement total.

---

## Verification

No PostgreSQL is available in this environment, so everything was checked
statically against harnesses:

| Check | Result |
| --- | --- |
| Engine executed against a mock cursor (9 reports × 3 comparison modes × 2 flag sets, all presets, 12 hostile payloads) | **201 builds / exports, 610 statements, 0 problems** |
| `%s` count vs bound parameter count on every statement | matched |
| Unique statements parsed as PostgreSQL with `sqlglot` | **35 / 35** |
| Every referenced table and column cross-checked against Odoo source | all valid and **stored** |
| Line-shape invariants (cell count == column count, unique ids, required keys) | asserted on every build |
| XLSX writer fed every produced cell (`write_number` type-asserted) | passed |
| Owl template compilation with Odoo's bundled Owl | **1 / 1** |
| Arabic translation completeness and placeholder integrity | **156 / 156** |

Harnesses live in `/tmp/sqlcheck` (`run_acc.py`, `sqlsyntax_acc.py`,
`refs_acc.py`) and `/tmp/owlcheck`.

---

## Layout

```
cb_accounting/
├── models/
│   ├── cb_account_report.py      engine core: catalogue, options, _where, line shape
│   ├── cb_report_statements.py   Balance Sheet, P&L
│   ├── cb_report_ledgers.py      Trial Balance, General & Partner Ledger
│   ├── cb_report_aged.py         Aged Receivable / Payable
│   ├── cb_report_tax_journal.py  Tax Report, Journal Audit
│   ├── cb_account_actions.py     drill-through + quick actions + period lock
│   └── cb_account_export.py      XLSX and PDF rendering
├── controllers/export.py         download endpoints
├── report/report_financial.xml   QWeb PDF template (one, for all nine)
├── views/cb_accounting_menus.xml app menu, 9 report actions, entry & config menus
├── static/src/{js,xml,scss}      Owl client action
├── security/ir.model.access.csv
└── i18n/ar.po                    156 / 156
```

## Relationship to `cb_analytics`

`cb_analytics` keeps its Finance tab as a *summary* and shows an **Open
Accounting** button when this module is installed (detected via
`'cb.account.report' in self.env`, so `cb_analytics` remains installable on its
own). Analytics answers *what is happening*; accounting owns *what the books
say*.
