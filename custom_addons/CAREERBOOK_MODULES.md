# CareerBook modules

Modules authored for this project (everything under `custom_addons/` whose
name starts with `cb_`, plus the `careerbook_theme*` branding modules).

---

## Important: "on the path" ≠ "installed"

This trips people up constantly, and is almost certainly why installed
modules were not appearing in the menu.

There are **three** separate states a module can be in:

| State | Means | Controlled by |
|---|---|---|
| **On disk** | The folder exists in the repo | git |
| **On the addons path** | Odoo can *see* it — it appears in Settings → Apps | `deploy/lean-addons.txt` (everything in `custom_addons/` is included automatically) |
| **Installed** | It actually runs, and its menus appear | `ODOO_INIT_MODULES` env var, **or** clicking *Install* in Settings → Apps |

A module can be on disk and on the path and still show **no menu at all**,
because it was never installed into the database.

### To make an app appear in the menu

**Existing database** — Settings → Apps → *Update Apps List* → search →
**Install**. (Developer mode may be needed to see the *Update Apps List*
button.)

**New database** — add the technical name to `ODOO_INIT_MODULES` in
`render.yaml`, which currently reads:

```
base,web,careerbook_theme,careerbook_theme_pos,cb_dashboard,cb_landing,cb_backup,cb_stock_guard,cb_stock_guard_pos,cb_pos_offline
```

**Already-deployed database that needs a module updated** — set
`ODOO_UPDATE_MODULES` to a comma list and redeploy.

> Note: the standard business apps — **Accounting** (`account`),
> **Marketing** (`mass_mailing`), **POS** (`point_of_sale`), CRM, Sales,
> Inventory, HR, Manufacturing and so on — are **already in this repo** and
> already on the addons path. They do not need to be written; they need to
> be *installed* from the Apps screen.

---

## The Alraja suite — `cb_alraja_setup`, `cb_cheques`, `cb_b2b_flow`, `cb_pos_guard`

Built for *Alraja for equipment* (تجارة عدد ومعدات): one company, one warehouse,
two activities — a retail counter (**B2C**) and a supply business for factories
(**B2B**) that pulls stock out of the shop and settles from a second bank
account.

| Module | What it does |
| --- | --- |
| `cb_alraja_setup` | Setup wizard: 8 journals with 5-character codes, the two analytic accounts, the `التوريدات` stock location, the POS config, journal-based analytic distribution + a 20-item audit (plus a permissions hint when the caller has no accounting access) |
| `cb_cheques` | Post-dated cheques in and out: register → collect/deposit → bounce, each with its accounting entry and bounce reason |
| `cb_b2b_flow` | Internal pull from the shop shelf to the supply shelf, and the settlement between the B2B and B2C banks |
| `cb_pos_guard` | Cashier shift guard: the drawer difference cannot be silently absorbed |

Two things worth knowing in deployment terms:

* They live in `custom_addons/`, i.e. directly on the addons path
  (`…,/opt/odoo/custom_addons`), next to `cb_landing` — nothing to configure.
  Before, they sat in a `Ragaa Modules/` folder whose name contains a space;
  Odoo never scans inside such a folder, so the apps were invisible in
  Settings → Apps no matter how many times the image was redeployed.
* `ODOO_UPDATE_MODULES` now lists all four, so an installed module is refreshed
  on every deploy exactly like the other CareerBook modules.
* `account.journal.code` is `Char(size=5)`: Odoo truncates silently, so
  `CSHB2C`/`CSHB2B` both became `CSHB2` and the B2B cash box ended up with no
  journal of its own. Every code in `cb_alraja_setup` is therefore five
  characters: `CSH2C`, `CSH2B`, `BNK2C`, `BNK2B`, `SAL2B`, `POS`, `CHQIN`,
  `CHQOU`.

Arabic documentation per module is in `custom_addons/<module>/README.md`; the
build specification and the install guide are in `Ragaa Modules/`.

---

## `cb_stock_guard` — no overselling

Blocks a quantity larger than available stock **as it is typed**, not after
the fact.

* **Covers** Sales Orders, Customer Invoices, Delivery Orders, and the POS
  keypad (via the auto-installing `cb_stock_guard_pos` bridge).
* **POS protection has two layers** — a live keypad/cart check for the
  cashier and an `@api.constrains` server backstop for synchronised/offline
  orders. A guarded POS receipt now creates its stock picking immediately,
  so inventory falls as soon as payment is confirmed rather than at session
  closing.
* **Other documents** use an `@api.onchange` that clamps the value live and
  warns, plus an `@api.constrains` backstop for imports and API writes that
  never fire an onchange.
* **Same-document awareness** — splitting one product across several lines
  cannot slip past the limit.
* **UoM-correct** — a line in "Dozens" is converted before comparison, so a
  12× oversell cannot pass.

**Settings** → Inventory → *CareerBook Stock Guard*: enforcement level
(Block / Warn), quantity basis (Free To Use / On Hand), and per-app toggles.

**Exemptions** — tick *Allow Overselling* on a product or a product
category, for drop-shipped or made-to-order goods.

Only **storable** products are ever checked; services and consumables are
untouched.

---

## `cb_pos_offline` — POS that survives an outage

Stock Odoo buffers orders but loses the session on reload and waits for a
human to retry. This closes those gaps.

* **Service worker** caches the POS shell, so reloading mid-outage still
  opens a working till. *Requires HTTPS.*
* **Automatic resync** with exponential backoff, plus an instant reaction to
  the browser's `online` event.
* **Unmissable banner** showing pending order count and retry state.
* **Blocks session close** while orders are unsynced.

**Settings** → Point of Sale → *Offline Mode* (per till).

**Limits, stated honestly:** offline orders live in **one browser**. Clearing
site data loses them, two offline tills cannot see each other's stock, and
integrated payment terminals need their own connection (cash and manual card
entry keep working).

---

## `cb_backup` — scheduled full backups

Database **and** filestore, on a schedule, with no master password.

* **Destinations** with independent folder, format, cadence and retention.
* **Formats** — `zip` (DB + filestore, restorable via Odoo's own database
  manager) or `pg_dump -Fc` (DB only, smaller).
* **Rotation** — keep last *N* and/or *N* days; the most recent backup is
  never deleted regardless of settings.
* **Audit trail** — every attempt logged with size, duration and error text.
* **Email alert** on failure.
* **Atomic writes** — dumps land in a temp file and are moved into place, so
  a crash can never leave a truncated file masquerading as a good backup.

Menu: **Backups**. A daily destination ships **archived** — enable it after
reviewing the folder.

> **Persistence:** on Render/Railway the folder must be inside the mounted
> disk (e.g. `/var/lib/odoo/backups`) or the files vanish on redeploy.
>
> **Restores are deliberately manual** — overwriting a live database should
> involve a human. Use `/web/database/manager`, and always restore into a
> *new* database name first.

---

## `cb_dashboard` — home dashboard

The screen users land on after login.

* Every app the user may open, **grouped by business area** instead of one
  flat alphabetical grid.
* **Live counters** (open quotations, unpaid invoices, deliveries due, my
  tasks), each degrading silently if the module is absent.
* **Search** across apps *and* their sub-menus.
* **Pinned favourites** per user.
* **Quick actions** — New Quotation, New Invoice, Open POS, etc.

Wired via `res.users.action_id` (Home Action), set by a post-install hook and
cleanly reverted on uninstall. Users can still change it themselves.

Access is derived entirely from the user's own menu tree, so the dashboard
grants **no** additional access.

---

## `cb_landing` — public landing page

Served at `/` in front of the login screen; also at `/careerbook`.

Sections: hero, about CareerBook, capabilities, a **CareerBook vs. standard
Odoo** comparison, audience, benefits, final CTA, footer. Sticky nav with a
persistent **Sign In** CTA.

* **Logged-in users skip it** and go straight to their workspace.
* The **Request Access** button is intentionally inert — it opens a
  placeholder modal explaining the flow is not wired yet. Hook it up when
  the endpoint is decided (`js-cb-request` in
  `static/src/js/landing.js`).
* Does **not** load `web.assets_frontend` — a deliberately tiny bundle for a
  static page.

* Depends on `website` and is the **single** owner of `/`. The old
  `cb_landing_website` bridge module has been removed and folded into
  `cb_landing`: having two modules declare `/` made the winner depend on
  module import order, which is why the landing page stopped appearing
  after both were activated. If a database still has `cb_landing_website`
  installed, uninstall it and update `cb_landing`.

**Turn it off** without uninstalling: set system parameter
`cb_landing.enabled = 0`.

---

## `careerbook_theme` — layout corrections

`careerbook_theme_pos` auto-installs when both the CareerBook theme and POS
are present. POS has a separate asset bundle, so this bridge replaces the
stock Odoo header mark with the CareerBook wordmark there too.

Added `static/src/scss/cb_fixes.scss`, loaded last in the backend bundle. It
fixes the "lines through text and things overlapping" symptom, which traced
back to broad inherited rules in the theme:

1. **`line-height: 1.9` on `[dir="rtl"]`/`:lang(ar)`** — right for Naskh body
   copy, but it inherited into every fixed-height widget (list rows, badges,
   buttons, inputs, navbar, statusbar), making text boxes taller than their
   containers. Now reset on those components and kept only for real body
   copy.
2. **`letter-spacing: 0 !important`** bleeding into Font Awesome / Odoo icon
   fonts, which position glyphs using tracking — icons drifted off-centre.
   Icons are now exempt.
3. **Stray separator rules** drawing a hairline across labels.
4. **`.o_menu_brand::after`** teal underline overrunning short/Arabic app
   names into the adjacent menu item.
5. **`.modal-content { overflow: hidden }`** clipping autocomplete and date
   pickers near a dialog edge.
6. Sticky list headers overlapping the first row; settings rails overlapping
   labels; staggered kanban cards.

If any specific page still looks wrong, send a screenshot — these were the
systemic causes, but a one-off view may need its own rule.

### Documents: three layouts, configurable invoices (17.0.1.2.0)

* `views/report_layouts.xml` — **CareerBook Modern / Compact / Sidebar**, each an
  `ir.ui.view` (qweb) with its own `report.layout` record, so the wizard
  *Configure your document layout* offers them next to Odoo's four. They are
  pure `web`, so they load everywhere.
* `views/report_invoice.xml` — nine switches on `res.company`
  (`cb_invoice_*`): discount column, tax column, line numbers, total in words,
  payment term note, payment QR, bank account, footer page numbers, notes.
  Settings → Invoicing → *CareerBook invoice* (`views/res_config_settings_views.xml`).
* `static/src/scss/cb_report_layouts.scss` — the same file is loaded into
  `web.report_assets_common` (the bundle the layout preview and wkhtmltopdf
  compile), never `web.assets_backend`, which reports do not load. Plain CSS, no
  `$o-*` variables: one undefined variable aborts libsass for the whole bundle.

Both account files are **not** in the manifest's `data` — see
`report_views.py` for why (the theme must install on a database without
Invoicing) and `deploy/check_report_views.py` for the checks that replace a real
database.

---

## `cb_whatsapp` — WhatsApp & click-to-call

Adds a **WhatsApp** button and a **Call** button wherever there is a phone
number, and logs every touchpoint in the record's chatter.

Three modules:

| Module | Covers | Installs |
|---|---|---|
| `cb_whatsapp` | Contacts, engine, templates, log, settings | manually |
| `cb_whatsapp_sales` | CRM leads, sales orders, customer invoices | auto, with CRM/Sales/Accounting |
| `cb_whatsapp_helpdesk` | Helpdesk tickets | auto, with Helpdesk |

Clicking WhatsApp opens a small dialog pre-filled with the customer's number
and a message built from a template that knows the record (opportunity name,
order number, amount due). The template follows the **customer's** language,
so an Egyptian client gets Arabic even when the rep works in English. After
review, WhatsApp opens in a new tab with the text ready to send, and the
message is written to the chatter as an internal note plus the
**WhatsApp & Call Log** for reporting.

**WhatsApp Web cannot be embedded inside Odoo.** Meta sends
`X-Frame-Options: DENY`, so every browser refuses to render it in an iframe.
No module can work around this. Typing inside Odoo requires the Meta Cloud
API (verified Business account, dedicated number, approved templates, per
conversation fees). The scaffolding for that is shipped under
**Settings → WhatsApp → Cloud API Account** but is deliberately inert — its
send method raises a clear error rather than pretending to work.

A number with no country code is ambiguous, so the WhatsApp button is
**hidden rather than guessing** — guessing would mean messaging a stranger.
`mobile` is preferred over `phone`, since WhatsApp only works on mobiles.

Templates use plain `{{ placeholder }}` substitution, not QWeb: QWeb executes
Python expressions and these templates are edited by sales staff. Arabic and
English starters are included and marked `noupdate`, so upgrades never
overwrite edited wording.

Full details in `custom_addons/cb_whatsapp/README.md`.

---

## `cb_analytics` — the analytical dashboard

**Analytics → Dashboard.** One screen that answers what sells, who buys, who
owes money, which supplier is a risk and what stock is dead — instead of a
report per question.

Eight tabs: **Overview, Sales, Products, Customers, Purchasing, Inventory,
Finance, POS**. Purchasing, Inventory and POS appear only when `purchase`,
`stock` or `point_of_sale` is installed; the module itself depends only on
`account`.

The **Overview** tab carries an *insights feed* — eleven automatic checks
(revenue swing, single-customer dependence, HHI concentration, 90-day overdue
balances, products sold below cost, stalled acquisition, dormant customers,
dead stock, negative stock, single-supplier spend, slow collection) each
stated in one sentence with the number that triggered it.

Every table row is clickable and opens the underlying documents with the same
period applied, so a figure can be verified rather than trusted.

**Numbers are invoice-based.** Revenue is posted customer invoices minus
credit notes, read from the company-currency columns, so the dashboard
reconciles with the general ledger. Margin and stock value use the product's
*current* cost and are labelled as estimates. Ageing is a snapshot of what is
owed today, not filtered by the selected period.

**Access is a deliberate grant.** Aggregates are computed in raw SQL, which
bypasses record rules, so the *Business Analytics / Viewer* and *Manager*
groups mean "may see company-wide figures". Accounting advisers get Viewer
automatically.

Fully translated to Arabic (254 terms) and RTL-aware.

Full details in `custom_addons/cb_analytics/README.md`.

---

## `cb_accounting` — Accounting

**The books.** A standalone app (own menu, own icon) holding everything
accounting-related: the financial reports *and* the entries behind them, so an
accountant never has to leave it to fix a figure they just questioned.

It exists because **Odoo Community ships no financial statements**.
`account.report` in `addons/account` is definition-only; the engine that
renders it lives in the Enterprise `account_reports` addon, which this
repository does not have. `cb_accounting` supplies that engine, computing
every number directly from `account_move_line`.

Nine reports: **Balance Sheet, Profit and Loss, Trial Balance, General
Ledger, Partner Ledger, Aged Receivable, Aged Payable, Tax Report, Journal
Audit**. Balance Sheet and P&L take comparison columns (previous period or
same period last year, up to four).

**Every figure is exportable and every figure is clickable.** Excel (real
numbers, so columns total in the spreadsheet) and PDF, both stamped with the
filters that produced them. Clicking a line opens the underlying journal items
or the record's own form — through the ORM, so record rules apply. Quick
actions in the report header create an entry, invoice or bill, open payments,
list the unreconciled items, or lock the period.

**Nothing is edited inside the report.** Entries are created and corrected
through `account.move`'s own form, so the balanced-entry constraint, lock
dates, sequencing and audit trail all still apply. The single write this
module performs is the period lock, and it refuses to move a lock date
backwards.

**Access is a deliberate grant.** Reads are gated at the RPC endpoint on
Odoo's own accounting groups (`account.group_account_readonly` and up), not
merely on the menu, because SQL aggregates bypass record rules. Locking needs
`account.group_account_manager`.

Fully translated to Arabic (156 terms) and RTL-aware.

`cb_analytics`' Finance tab remains a summary and grows an **Open Accounting**
button when this module is installed; `cb_analytics` stays installable without
it.

Full details in `custom_addons/cb_accounting/README.md`.

---

## `cb_dev_guard` — the technical administrator lock

Two things are locked behind one account — `me@shadyjad.com`, the CareerBook
**technical administrator** (see `models/cb_tech_admin.py`):

* **developer mode** (`?debug=…` is swallowed until the gate is unlocked), and
* **app management** (install / remove / update, from the Apps screen or the
  Settings toggles).

The password is the **database password** (`db_password`, i.e. `DB_PASSWORD`
/ `DATABASE_URL` on Railway/Render). It is never stored in the Odoo
database. Unlocking is done from the lock icon in the top bar and lasts
`cb_dev_gate.ttl_minutes` (default 120).

Since 17.0.1.3.0 the gate belongs to that **one login**, not to the
administrator group:

| Who | Unlock the gate | Developer mode | Manage apps | Edit record rules / access rights |
|---|---|---|---|---|
| `me@shadyjad.com` | yes, with the DB password | yes, while unlocked | yes, while unlocked | yes |
| any other administrator | **no** | no | no | **no** |

And the account itself is hidden:

* a **global record rule** on `res.users` removes it from every search and
  read performed by anybody else (administrators included), while the
  technical administrator still sees all users;
* `res.users.write` / `unlink` overrides refuse password resets, archiving,
  deletion and renames of that record, and freeze its `login` even for
  itself (that login *is* the identity of the gate — change it with a direct
  SQL update if you ever must);
* `ir.rule` and `ir.model.access` can only be written by that account from
  the interface, so the hiding rule cannot be deleted by another admin;
* a debug mode left in a browser session by another account is cleared on
  the next request.

Command-line runs (`odoo-bin -i / -u`, which is how `deploy/entrypoint.sh`
updates modules, and which is why this module is in `DEFAULT_UPDATE_MODULES`)
carry no HTTP request and are never blocked.

**Limits worth knowing.** Anything outside the Odoo interface — psql, an
`ssh`/shell session, a database restore — can of course read and change
everything. Within the interface, traces remain that this module does not
erase: the account's **contact record** still exists in Contacts, and
messages it posted in the past keep its author name in the chatter. Tell a
maintainer if you want those masked as well.

### Limited administrators (17.0.1.4.0)

Every Settings administrator **except** `me@shadyjad.com` is a *limited
administrator*: they run the project from Settings and lose every switch that
could undo the lock.

| What | How it is enforced |
|---|---|
| **Apps** menu, module install / uninstall / upgrade | menu re-pointed to `cb_dev_guard.group_tech_admin` + `ir_module_module.button_*` refuse anybody else |
| **Technical** menus (server actions, views, sequences, parameters) | menu re-pointed + `base.group_no_one` removed from their account on every boot |
| **Developer mode** | `?debug=…` swallowed by `ir.http._handle_debug`; the *Developer Tools* block is hidden from the Settings page (CSS class set from `session_info`) |
| **Creating / deleting users** | `ir.model.access` for `base.group_erp_manager` loses `create` and `unlink`; the technical administrator gets them back through a row on `group_tech_admin`. Odoo then removes the *New* / *Invite* / *Delete* buttons by itself |
| **Archiving users, and any level above their own** | `res.users.write` refuses `active` (archiving is a deletion the records still show), refuses a `login` equal to `me@shadyjad.com` (the identity would otherwise be taken over by renaming), and validates every `groups_id` addition against the writer's *own* groups: a level he does not hold is refused. The check is dynamic, so a group added later anywhere is closed by default. `res.groups` itself is closed too — no creating/deleting groups, no `implied_ids` rewrites, no membership writes on the four power groups — otherwise one RPC call (`res.groups.write([tech_group], {'users': [(4, me)]})`) would undo the whole policy |
| **What a limited administrator *can* do (17.0.1.6.0)** | everything else on the users list: name, e-mail, login, password, language, timezone, company, signature — and handing out access rights he holds himself (a Sales Manager, an Accountant, his own level). The *Invite New Users* box and the *Default Access Rights* template are hidden from his Settings page, because both hand out levels to accounts that do not exist yet |
| **Website app, website settings, front-end editor** | `website` implies its *designer* group on `base.group_system`, i.e. every Settings user was a website designer. That implication is moved to `group_tech_admin`, so the app menu (declared for `base.group_user`!), the settings block, the *Edit* button and the write access on `website` all disappear for limited administrators |

The policy is **reconciled on every server start and every module update**
(`models/cb_limited_admin.py`, called from `_register_hook` and from
`data/limited_admin.xml`), so:

* no list of logins has to be maintained — *limited* is the default, the
  technical administrator is the exception derived from the login in
  `models/cb_tech_admin.py`;
* a group granted by hand, or a `-u website` that re-adds its implication,
  is undone at the next boot (the change is logged as
  `cb_dev_guard: limited-administrator policy applied: …`);
* the *Apps* and *Technical* menus, and the `create`/`unlink` bits on
  `res.users`, are given back if the module is ever uninstalled
  (`hooks.py`).

To give somebody the full power on purpose: add them to **CareerBook
Technical Administrator** (`cb_dev_guard.group_tech_admin`) — and accept that
it lasts until the next reconciliation, which keeps only the account whose
login is hard-coded in the module. That is deliberate: the policy is defined
by source code, not by a checkbox in the database.

**Two kill switches** (17.0.1.4.1) put the database back to stock Odoo — Apps
menu for the Settings group, Technical menu for Technical Features,
`create`/`unlink` on `res.users`, Website menu for every internal user and the
website-designer implication back on `base.group_system` — without touching a
line of code and **without needing the web interface**:

| Switch | How |
|---|---|
| environment | set `ODOO_CB_LIMITED_ADMIN=0` on the service (Railway / Render) and restart |
| system parameter | Technical → Parameters → System Parameters: `cb_dev_guard.limited_admin = 0` |

Both are read on every boot; the revoked groups are not handed back
automatically (the policy does not record who had them — grant them by hand if
you need to).

### Why does this administrator see *that*? (17.0.1.6.0)

A deployment has no shell, so the module answers the question over HTTP:

```
https://<your-odoo>/cb_dev_guard/whoami
```

It returns JSON for the account that asks — the groups it holds, which of the
guarded groups it has, the Settings menus it can reach, how many users it
actually sees (against the count printed on the Settings page), whether the
actions behind *Manage Users* / *Add Languages* / *Manage Companies* are
readable for it, and whether it can open the Settings form at all. Read-only,
and restricted to Settings administrators; it never describes anybody else.

### Making an administrator (17.0.1.5.0)

Before this release the module could only take rights away, so an account that
was not already in Settings never got the app. It now ships the group that
grants it — **CareerBook Administrator** (`cb_dev_guard.group_limited_admin`,
which implies `base.group_system`, the group the Settings app and General
Settings actually require). One tick, in any project, no configuration:

```
Settings → Users → <user> → Access Rights tab
         → Administration → ☑ CareerBook Administrator
```

From then on the account opens Settings (General Settings, Users & Companies)
and stops at the technical administrator's switches: no Apps menu, no Technical
menus, no developer mode, no user creation or deletion, no other user's groups
or password, no Website app. Untick the box to remove the level. The box comes
with the image, so every project has it, and it is not tied to any login —
tick it for as many accounts as the project needs.

`ODOO_CB_ADMINS` is **optional**, for automated provisioning only: when it is
set (Railway/Render Variables) or the system parameter `cb_dev_guard.admins`
holds a login list, the box is ticked for those logins on every boot. Empty —
the default — the module grants nothing and logs nothing.

Only *additions* are automated: removing a login from the list does not take
the group away. `me@shadyjad.com` is never added to that group.

New users are cleaned at creation time (`cb_strip_revoked_groups`) because
Odoo copies every new internal user from `base.default_user`, and `website`
gives that template its designer group — without this, each new administrator
would keep the Website app and the front-end editor until the next restart.

**The Settings app must stay at the root of the menu tree** (17.0.1.4.2). Odoo
only renders a menu when its whole ancestor chain is visible, and the Apps menu
is hidden from every limited administrator — so a database where
`base.menu_administration` had been re-parented *under* `base.menu_management`
lost the Settings app for them (the technical administrator kept it, because he
still sees Apps). Stock Odoo declares Settings as a top-level menu; the policy
puts it back there, refuses to hide a menu that is an ancestor of the Settings
app, and afterwards verifies with Odoo's own visibility computation that a real
Settings administrator can still see Settings — logging the blocking ancestor
by name if not.

**Two repairs for a broken database** (17.0.1.6.1):

* **`base.default_user` recreated.** If that row was hard-deleted while its
  XML-ID survived, every module that updates the template — `im_livechat`,
  `mail_bot`, `hr`, `account`, … — fails with
  `Cannot update missing record 'base.default_user'`, so apps like
  `cb_no_chatbot` (which pulls `im_livechat`) cannot be installed at all; and
  `res.users._default_groups` returns nothing, so newly created users start
  with no groups. The policy recreates the record exactly as `base` declares
  it (name *Default User Template*, login `default`, inactive, in *Internal
  User*), re-points the XML-ID at it and logs a warning. Modules that own
  extra groups on that template re-add them on their next `-u`.
* **No required field inside a hidden Settings block.** `auth_signup`,
  `website` and `sale` all declare the *Customer Account* field
  (`auth_signup_uninvited`) as `required="True"`, and it lives inside blocks a
  limited administrator may not see (Website, Sales, Permissions). The client
  therefore never loads a value for it and **every save of the Settings page is
  refused** with `Invalid fields: Customer Account` — which is what made the
  whole Settings app unclickable for a limited administrator. A view applied
  last drops `required` on every copy of the field; it is a computed value, so
  it is never empty for the accounts that do see it.

  **Where "last" has to live is not obvious** (17.0.1.6.2). The first attempt
  inherited `base_setup.res_config_settings_view_form` with `priority=99` and
  broke *every* Settings page with `ValueError: Element '<xpath
  expr="//field[@name='auth_signup_uninvited']">' cannot be located in parent
  view`: Odoo combines inherited views with a depth-first walk
  (`ir.ui.view._combine`, `queue.appendleft`), so **a child of base_setup's
  view runs before a sibling of it whatever its priority** — and `website`'s
  view is the sibling that deletes `auth_signup`'s copy of the field. The relax
  view inherits `base.res_config_settings_view_form` itself (a sibling,
  `priority=999`, hence applied after `base_setup` 0, `sale` 10, `auth_signup`
  16 and `website` 20).

  **That view could not work, and 17.0.1.8.0 removes it** — see *the Settings
  page, for good* below. Its xpath had a second arm,
  `//field[@name='auth_signup_uninvited'] | //form`, meant as a fallback; Odoo
  applies an `attributes` spec to the **first** node its xpath finds
  (`locate_node` → `nodes[0]`), and in document order the `<form>` root of the
  union comes before the field. So `required="False"` was written on the form,
  where the web client ignores it, and the two copies of the field in a real
  database (`sale`, `website`) stayed required. `deploy/check_settings_view.py`
  said "all scenarios pass" because it applied every spec to *every* match —
  it now stops at the first one, like Odoo, and prints how many copies of the
  field remain required.

  `deploy/check_settings_view.py` replays that ordering from the XML in the
  repository (no database needed) and prints, per scenario, the order in which
  the views are applied and whether each of our xpaths still matches. Run it
  before any change to a Settings view:

  ```sh
  python3 deploy/check_settings_view.py
  ```

### Three defects the production log exposed (17.0.1.7.0)

None of these three could be seen from the interface — only the deploy log shows
them, and two of them "fail silently" by design (a policy step catches its own
exception and continues, which is correct: one bad step must not abort `-u`).

* **`KeyError: 'complete_name'` — the revoked-groups step never ran.** The step
  read the group names with `groups.mapped('complete_name')`, but `res.groups`
  spells that field **`full_name`**; `complete_name` belongs to `ir.ui.menu`.
  Worse, the exception was raised while the log line was being *formatted*, i.e.
  before the `groups_id` write, so every boot logged

  ```
  ERROR cb_dev_guard: step 'revoked_groups' … failed; continuing with the remaining steps
  ```

  and nothing was revoked. Names now go through `_group_names()`, and the write
  happens **before** the log line (`_write_then_log`), so a formatting mistake
  can never skip the write again. A static test (`ast`, not a regex — it must not
  trip on the docstring that explains this) refuses `mapped('complete_name')` in
  the module.

* **`Invalid fields: Customer Account`.** `auth_signup` — and `sale`, `website` —
  declare `auth_signup_uninvited` as `required="True"`. The whole Settings page
  is **one record** (`web/static/src/webclient/settings_form_view/settings_form_compiler.js`
  compiles every `<app>` into a single `SettingsPage`), and the client validates
  every field of the arch (`model/relational_model/record.js`, `_checkValidity`),
  not only the visible tab. So a required field with no value blocks *every* save,
  on *every* tab, for *everybody* — even when the block holding it is hidden by
  our `groups` attribute. Odoo takes that value straight from the system
  parameter `auth_signup.invitation_scope` and does **not** validate it
  (`res_config.py: default_get` → `get_param(key, field.default(self))`), so a
  stored value the selection cannot display reached the client untouched. Now:
  `_cb_step_customer_account` resets an unusable parameter to `b2c`, and
  `res.config.settings.default_get` coerces the value again on the way out (the
  parameter is editable by hand from the interface).

* **The deploy's two safety nets never ran.** `deploy/filestore_check.py` and
  `deploy/asset_check.py` were started as `python3 /opt/odoo/deploy/…`, and
  Python puts the *script's* directory on `sys.path` — not `/opt/odoo` — so both
  died with `ModuleNotFoundError: No module named 'odoo'` on every boot:

  ```
  >> Pass 1.4: checking the filestore against ir_attachment...
  ModuleNotFoundError: No module named 'odoo'
  >> !! filestore check could not run (see above).
  ```

  Both scripts now bootstrap `sys.path` themselves and the entrypoint exports
  `PYTHONPATH=/opt/odoo`. That is what makes a deployment **without a mounted
  volume** work: Pass 1.4 deletes the attachment rows whose file is gone, so
  `/web/image` and the compiled bundles rebuild instead of answering 500. What a
  volume (or its absence) changes is only whether *uploads* survive a deploy.

### Attachments without a volume (17.0.1.7.0)

`/var/lib/odoo` is only persistent if a Railway Volume is mounted there. Without
one, every deploy starts with an **empty filestore while the `ir_attachment`
rows live on** in Postgres: `/web/image` and the compiled CSS bundles answer
500 (the "unstyled Odoo" symptom), and Pass 1.4 of the entrypoint deletes the
dead rows so at least the 500s stop.

Uploads still would not survive a deploy, so the policy now looks at the data
directory at boot:

* data directory on its own filesystem (a mounted volume) → **nothing changes**,
  Odoo keeps storing files on disk;
* data directory on the container's own filesystem (no volume) → the policy sets
  `ir_attachment.location = 'db'`, i.e. new attachments (uploaded images,
  documents, and the compiled asset bundles) are stored **in Postgres**, and
  whatever is still on disk is copied over, 500 files per boot, so the switch
  itself never loses anything.

```sh
ODOO_CB_ATTACHMENTS=db     # force database storage
ODOO_CB_ATTACHMENTS=file   # force the data directory (default when a volume exists)
ODOO_CB_ATTACHMENTS unset  # detect: db without a volume, file with one
```

The trade is database size for durability, which is the right one when there is
nowhere else to put the files. Mounting a volume later is still worthwhile;
existing database-stored attachments keep working from there.

### The red CSS banner and the Settings page, for good (17.0.1.8.0)

Two symptoms, one release each, both finally explained by the source:

**1. `A css error occured, using an old style to render this page.`** A red band
on top of *Configure your document layout* and of every invoice **PDF**. The
report bundle (`web.report_assets_common`) lists
`web/static/asset_styles_company_report.scss` — a path that is **not a file of
the source tree**: `addons/web/data/report_layout.xml` creates an
`ir.attachment` with that URL, and `res.company._get_asset_style_b64()` derives
its content from the companies' document layout. Without a volume the deploy
wipes the filestore, so the bytes vanish; Pass 1.4 then deleted the row as well
(its URL does not start with `/web/assets/`, so it was classified as an upload)
and `res.company._update_asset_style()` never recreated it — it starts with
`env.ref('web.asset_styles_company_report')` and gives up when the xml id is
gone. `StylesheetAsset._fetch_content` then reports a `css_error`, and
`Bundle.css()` serves the `body::before` band instead of the stylesheet
(`odoo/addons/base/models/assetsbundle.py`).

Fixed twice, because there are two ways to lose it:

* `cb_dev_guard`'s boot step `report_style` rebuilds the attachment from the
  database, restores the xml id `web.asset_styles_company_report`, and drops the
  compiled bundles so the next page view re-compiles them;
* `deploy/filestore_check.py` keeps every attachment whose URL is an asset
  *source* (`is_asset_source`): only compiled `/web/assets/…` bundles and uploads
  are ever deleted. A missing source is reported by name in the log.

**2. `Invalid fields: Customer Account`.** Fixed where the value has to exist.
`res.config.settings` (`custom_addons/cb_dev_guard/models/res_config_settings.py`)
fills `auth_signup_uninvited` in `default_get` **and** in `onchange` — the two
places the web client builds its record from — and repairs it once more in
`create` if it arrives empty. The previous `default_get` gave up when the field
was computed, and `website` makes it computed
(`compute="_compute_auth_signup_uninvited"`, over the current website), so the
record had no value at all on the account that complained.

The Settings page is also whole again: `view_general_configuration_limited_admin`
keeps its xml id (deployed databases have it, and Odoo keeps the arch of a
record that disappears from a data file) but now carries `<data/>`, i.e. no
specs. The "Invite New Users" box and the "Default Access Rights" block are
visible; what stops a limited administrator from creating or deleting users is
the access rights, not a hidden box.

### The layout preview died on a CSS-in-Python attribute (careerbook_theme 17.0.1.2.1)

*Configure your document layout* answered with

```
QWebException: Error when compiling xml template
SyntaxError: invalid decimal literal
Template: careerbook_theme.external_layout_cb_sidebar
Node: <div … t-att-style="border-left: 5px solid {{ company.primary_color or '#002244' }};"/>
```

`t-att-style` takes a **Python expression**; only `t-attf-style` interpolates
`{{ }}` / `#{}`. Written the wrong way, QWeb compiles the CSS as Python
(`values.get('border')-values.get('left'): 5values.get('px')…`) and the whole
document fails — for every company, since the layout is compiled on render.

* the attribute is now `t-attf-style`;
* `deploy/check_report_views.py` grew a **qweb attributes** section: it refuses
  any `t-att-*` (non-f) attribute containing `{{`/`#{` in **every** data file
  under `custom_addons/` (119 today), and any `border` in the inline style of an
  `article` element — in a PDF a container border runs straight *through* the
  totals, which is exactly what the three layouts looked like;
* the layouts were redrawn so they differ in **structure**, not in colour:
  *Modern* = centred masthead (logo, tracked capitals, contact line, teal double
  rule), *Compact* = one dense header block with no rules but a single hairline,
  *Sidebar* = the logo inside a solid colour block that also carries the page
  number in the footer. All of it is tables and block elements (wkhtmltopdf
  renders an old WebKit: no flexbox, no grid), and the *Compact* footer is a
  table instead of two floats, so the page number cannot land on the last line of
  the invoice.

### Adding a language failed with `int('')` (17.0.1.8.1)

Settings → Translations → *Add Languages* answered with a bare `RPC_ERROR`:

```
File "/opt/odoo/odoo/tools/translate.py", line 767, in __iter__
    'res_id': int(line_number),
ValueError: invalid literal for int() with base 10: ''
```

No module is named, because the culprit is a **`.po` file of an installed
module**: `base_language_install.lang_install` → `_load_module_terms` →
`TranslationImporter.load_file` → `PoFileReader.__iter__`, which turns every
`code:` reference of an entry into `int(line_number)` — the line number being
whatever polib parsed after the last colon. Odoo's own `.po` files always write
`code:addons/…/file.py:0`; ours (`cb_accounting/i18n/ar.po`,
`cb_analytics/i18n/ar.po`, 222 references) were written without it, so **no
language could be installed at all** — Arabic included. The same reader feeds
`CodeTranslations`, i.e. the web client's translations, so the Arabic interface
was broken by the same files.

The reader also does `re.match(r"(module[s]?): (\w+)", entry.comment).groups()`,
so an entry without its `#. module: <name>` comment raises `AttributeError` the
moment somebody hand-edits a `.po`.

Related: 27 menu labels of `cb_accounting` were referenced as
`code:addons/cb_accounting/views/cb_accounting_menus.xml`, but a menu name is a
database field — Odoo imports those as `model:ir.ui.menu,name:<xmlid>` (and a
view string as `model_terms:ir.ui.view,arch_db:<xmlid>`). They were rewritten, so
the Arabic menus now actually translate instead of being silently skipped.

```sh
python3 deploy/check_translations.py            # every .po of every module
python3 deploy/check_translations.py cb_analytics
```

It emulates that reader (polib + the same regexes), and additionally warns when
a translation drops a `%s` / `%(name)s` placeholder of its source, when a `msgid`
is duplicated, and when a `code:` reference points at a data file. All 62 `.po`
files of `custom_addons/` pass; the suite keeps it that way
(`test_translation_files_can_be_loaded`,
`test_layouts_never_interpolate_in_a_python_attribute`).

### `t-field` on a `<td>` killed the Compact layout (careerbook_theme 17.0.1.2.2)

*Configure your document layout* — and every invoice PDF using **CareerBook
Compact** — answered with

```
AssertionError: QWeb widgets do not work correctly on 'td' elements
Template: careerbook_theme.external_layout_cb_compact
Path: /t/div[3]/table/tr/td[1]
Node: <td class="cb_footer_text cb_footer_left" t-field="company.report_footer"/>
```

`ir_qweb._compile_directive_field` (`odoo/addons/base/models/ir_qweb.py:2119`)
refuses `t-field` on `table`, `tbody`, `thead`, `tfoot`, `tr`, `td`, `th`,
`caption`, `colgroup`, `col`, `li`, `ul`, `ol`, `dl`, `dt`, `dd`: the widget
renders markup *inside* the node, and the parser would not accept `td > td`.
The value goes one node deeper — one line, but the layout cannot render without
it:

```xml
<td class="cb_footer_text cb_footer_left">
    <span t-field="company.report_footer"/>
</td>
```

Modern and Sidebar already had the `<span>`; Compact was the only one with the
attribute on the cell. The assertion fires while the template is **compiled**,
so it takes the whole `web.report_invoice_wizard_preview` down, not just the
footer — which is why the dialog itself crashed.

Three visual defects came with the same screenshots and are fixed in the same
release:

* **A wide logo won the Sidebar column.** `table-layout` was `auto`, so the
  logo's intrinsic width beat the 17 mm cell and the two address columns were
  pushed into each other (the "Contact" label ended up at the page edge). Both
  Sidebar tables are `table-layout: fixed` now, with the widths on the cells,
  and the logo is capped at `14 × 11 mm` inside an `overflow: hidden` box.
* **The monogram printed the whole company name** inside that 14 mm box.
  `cb_sidebar_initials` is two letters now (`(company.name or '')[:2]`).
* **The totals rule was printed across the word "Total".** Odoo draws it with
  `.border-black td { border-top: 1px solid black !important }`, and without
  vertical padding the rule lands on the caps. `#total tr.o_total > td` /
  `tr.o_subtotal > td` now carry their own padding (and a 2 px brand rule for
  the total), with `!important` because Odoo's rule has it too.

```sh
python3 deploy/check_report_views.py     # new "field widgets" section
```

It mirrors Odoo's list of forbidden tags over all 119 XML files of
`custom_addons/`, next to the `qweb attributes` section that catches the
`t-att-style` family; `test_field_widgets_are_never_on_a_table_element` runs the
same check inside the test suite, and the two static tests now strip XML
comments first — the files document the *broken* snippets, and a naive grep
flagged them.

### Richer invoices and three document layouts (17.0.1.8.0)

The stock invoice prints one way; `careerbook_theme` adds

* **three layouts** — *CareerBook Modern*, *Compact* and *Sidebar*, each a full
  copy of the structure of `web.external_layout_standard` (header /
  `web.address_layout` / `article` / footer, `<t t-out="0"/>`) with its own
  `report.layout` record, so they appear next to Striped / Light / Boxed / Bold
  in *Configure your document layout*; colours follow
  `company.primary_color` / `secondary_color`;
* **nine switches** on the company, in Settings → Invoicing → *CareerBook
  invoice*: discount column, tax column, line numbers, total in words, payment
  term note, payment QR code, bank account (name / IBAN / holder), page numbers
  in the footer, and a free HTML note printed at the bottom. They are company
  fields (not `ir.config_parameter`) so a multi-company database can print two
  different invoices.

Two things are easy to get wrong here, and both are checked from the
repository:

* `careerbook_theme` must install on a database **without** `account` (the image
  installs `base,web,careerbook_theme` on a fresh database). An `<xpath>` record
  inheriting `account.report_invoice_document` cannot be loaded then, so
  `views/report_invoice.xml` and `views/res_config_settings_views.xml` are **not**
  in `data`; `report_views.py` hands them to Odoo's own loader
  (`convert_xml_import`) once `account` is installed — from `post_init_hook` and
  from `_register_hook` on every start;
* an `attributes`/`before`/`after` spec lands on the **first** matching node
  only, so every xpath here targets a **named** node (`name="th_discount"`,
  `name="td_taxes"`, `name="comment"`), never `//td[2]`.

```sh
python3 deploy/check_report_views.py
# replays the specs against the real account templates, asserts the company
# fields they read exist, checks the three layouts print a body and a footer,
# and validates every data file against odoo/import_xml.rng
```

The lesson is in the tests: `test_revoked_groups_step_reports_what_it_revoked`,
`test_customer_account_default_is_never_empty`,
`test_broken_customer_account_parameter_is_repaired`,
`test_no_group_field_is_read_as_complete_name`,
`test_the_deploy_helpers_can_import_odoo`,
`test_attachments_go_to_the_database_without_a_volume`,
`test_customer_account_default_is_filled_even_when_computed`,
`test_report_style_is_restored_when_the_row_is_gone`,
`test_filestore_repair_never_deletes_an_asset_source` — the suite had a test for the revoked
group all along, and it would have caught the first defect the day it was
written. Run the suite (`--test-tags /cb_dev_guard`) on every change to this
module; a green manual check in the browser is not a test.

**Fail-safe rules**, because a hidden menu is worse than a visible one:

* if the account `me@shadyjad.com` cannot be found, the policy applies
  **nothing** and logs an error — the Apps/Technical/Website menus are only
  offered to that account, and hiding them behind an empty group would hide
  them from everybody;
* if `cb_dev_guard.group_tech_admin` is empty, the menus are left alone
  (`cb_dev_guard: ... is empty — leaving the menus visible ...`);
* every step runs isolated: one failing step is logged and the others still
  apply;
* the data file calls `cb_apply_safe`, so an exception can never abort a
  `-u` deployment;
* every run that changes something logs
  `cb_dev_guard: limited-administrator policy applied: …` with the login of
  the technical administrator — that line is the first thing to look at when
  a menu or a button is missing.

**Do not delete the accounts Odoo creates by itself** — `public`,
`portal_template` / `portaltemplate`, `__system__` (uid 1, OdooBot) and
`default`. They are referenced by `ir.model.data` and by the portal and
website machinery; deleting them breaks the database, and Odoo refuses to
delete some of them anyway. Archiving an extra *human* administrator you no
longer use (Settings → Users → Archive) is fine — it keeps its history.

---

## `cb_no_chatbot` — the bots are off, the data stays

Odoo 17 ships three separate "chatbots"; this module switches all of them off
without deleting anything.

| What | Field it changes | Effect |
|---|---|---|
| **OdooBot** (`mail_bot`) | `res.users.odoobot_state = 'disabled'` | no onboarding conversation, for existing users (install hook) and new ones (`create`) |
| **Chatbot scripts** (`chatbot.script`) | `active = False` | every script archived; `create`/`write` keep new ones archived |
| **Live-chat rules** (`im_livechat.channel.rule`) | `chatbot_script_id = False` | no rule can start a bot; the removed links are saved in `cb_no_chatbot.saved_rule_links` |
| **Website chat button** (`website.channel_id`) | unlinked | the bubble disappears from the public site |

Nothing is uninstalled: scripts, steps, answers, channels, past conversations
and visitors all remain in the database. The module `auto_install`s where both
`mail` and `im_livechat` are installed, so a database without Live Chat is
left alone.

**To bring a bot back deliberately**, set the system parameter
`cb_no_chatbot.allow` to `1` (Settings → Technical → System Parameters). The
guards stop forcing the archived state, a script can be reactivated and
attached to a rule again, and *Website → Settings → Live Chat* gives the
bubble back.
