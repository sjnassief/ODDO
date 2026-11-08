# CareerBook — Sales Quotation Sheet · ورقة عرض السعر

A second, printable quotation for `sale.order`: the **catalogue layout** a
workshop actually sends a customer — one row per line with the picture, the
brand, the quantity, the unit price and the line total, in Arabic and English,
branded from the company record.

It sits next to Odoo's own **Quotation / Order** report. Both are bound to
`sale.order`, so both appear in the same Print menu; nothing standard is
modified or replaced.

There are **three** ways to reach it, because the first one is the only one
people look for and it is the one that is easiest to miss:

1. **The button in the quotation form** — open a quotation; *Quotation Sheet*
   sits in the header, next to *Send by Email*. One click, no menu.
2. **The ⚙ Action menu** on an open quotation, or the *Print* entry of the
   *Action* dropdown in the quotations list — the item is called
   **Quotation Sheet (catalogue)**.
3. **A plain URL**, which needs no menu at all and proves the module is
   installed:

   ```
   http://YOUR-SERVER/report/html/cb_sales_quote.report_quotation_sheet/ORDER_ID
   ```

   (`/report/pdf/…` gives the PDF; `ORDER_ID` is the number in the quotation's
   URL, `/odoo/sales/ORDER_ID`.)

### The report is not in the menu / the label did not change

The *Print* menu is built from the bindings Odoo sends to the web client **when
the page is loaded**. After installing or upgrading this module:

1. **Reload the browser with Ctrl+Shift+R** (not F5). A stale client keeps the
   old menu — this is the usual cause.
2. Check the module is really installed: **Apps → search "Sales Quotation
   Sheet"** must show *Installed*. Installing the *App* from the list and then
   pressing *Upgrade* (`-u cb_sales_quote`) are not the same thing: an upgrade is
   what loads new views and a new menu entry.
3. Confirm the report exists: **Settings → Technical → Reports → Reports**,
   search `cb_sales_quote`. The record is *Quotation Sheet (catalogue)* bound to
   *Sale Order*. If it is there, the report is installed and only the client
   cache is stale.
4. Still nothing? The report is bound without a group, so a user who can read
   `sale.order` can print it. If that user cannot, the problem is the module
   state, not the permissions.

![Page 1](static/description/sheet-page-1.png)

---

## What is on the sheet

| Area | Content |
| --- | --- |
| Letterhead | Company logo, name, tagline, address out of **Settings → Companies**; the document title in both languages; quotation number, date, validity date |
| Parties | **Bill to** card (customer name, address, tax ID, phone, e-mail) and a reference card (customer reference, salesperson, payment terms, currency) |
| Lines table | `#`, **Brand · الماركة**, **Picture · الصورة**, **Item · الصنف** (name, internal reference, short description), **Qty · الكمية**, **Unit price · سعر الوحدة** (with the discount under it), **Total · الإجمالي** |
| Sections | A `line_section` of the order prints as a full-width band, so the catalogue keeps the grouping the salesperson used |
| Totals | Subtotal, each tax group with its base, then the grand total on a navy band |
| Below | Amount in words, the company's sheet notes (warranty, delivery, payment), and two signature boxes |

### What adapts by itself

* **Brand column** — dropped when no line of the document has a brand.
* **Picture column** — dropped when no line has a picture.
* **Bilingual labels** — every fixed label is printed in English *and* Arabic
  when the company's switch is on; in an **Arabic session** the Arabic comes
  first and the English underneath. Product names are printed exactly as
  stored, never translated.
* **Page count** — the table header repeats on every page, a row never breaks
  across pages, and the totals and the signature block are kept together.

---

## Configuration

**Settings → Sales → Quotation Sheet**

| Setting | Effect |
| --- | --- |
| Bilingual sheet (Arabic + English) | Both languages on every fixed label |
| Show the brand column | Print the brand column (auto-hidden when empty) |
| Show the product picture | Print the picture column (auto-hidden when empty) |
| Sheet notes | The text under the lines: warranty, delivery, payment terms |
| Letterhead tagline | The small line under the company name |

The colours, logo and address are **not** settings of this module: they are
read from **Settings → Companies → *your company***, so a second company prints
its own letterhead from the same database. When a company has no colour set the
module falls back to a navy/red pair (`#1F3864` / `#C00000`) that stays legible
on white.

### Brand

`product.template.brand_id` → a small `cb.product.brand` model (name, logo,
website, parent). The brand is copied onto each `sale.order.line` and stays
editable there, because the same machine is often re-badged by a supplier.

**Sales → Configuration → Brands** manages the list. A brand typed on the line
wins over the brand of the product.

---

## Install

```bash
# the module lives in custom_addons/
./odoo-bin -c odoo.conf -d YOUR_DB -i cb_sales_quote --stop-after-init
```

Then **Apps → Update Apps List → Sales Quotation Sheet → Install**. It depends
on `sale_management` only.

---

## Tests

The report is the one part of a module the ORM never exercises, so every test
**renders the sheet** and asserts on the HTML:

```bash
./odoo-bin -c odoo.conf -d YOUR_DB --test-tags /cb_sales_quote --stop-after-init
```

Covered: labels in one and in two languages, an Arabic session (the same label
must not print twice), the brand/picture columns appearing and disappearing, a
line brand overriding a product brand, the totals matching `sale.order.tax_totals`,
an order with no lines, and a company with no logo, colours or address at all.

---

## Notes

* The module needs no third-party dependency (no OCA `product_brand`, no
  `stock`, no `purchase`).
* Pictures are printed from `image_256`, not `image_1920`: a four-page sheet of
  1920 px PNGs is 4 MB that wkhtmltopdf has to downscale for every row.
* **The `<style>` block must live inside `div.article`.** Odoo's
  `ir.actions.report._prepare_html` keeps only the `div.article` element and
  re-wraps it in `web.minimal_layout` before calling wkhtmltopdf. Everything
  outside it — `div#wrapwrap`, `main`, and any `<style>` sitting there — is
  dropped. A stylesheet declared outside the article looks perfect in the
  browser and prints as a completely unstyled sheet: navy band, bare table, and
  the rows stacked as one long line. `tests/test_prepared_html.py` renders
  through `_prepare_html` and asserts on the tree, so this cannot come back.
* Nothing in the sheet is positioned with `float`. A floated label is out of the
  flow and paints *over* its neighbour when the box is narrower than the two of
  them — the Arabic and English halves of a card title collided exactly that
  way. Two-cell tables do the same job and cannot overlap.
* The inner table of the letterhead (logo + name) must **not** be
  `table-layout: fixed`: the logo cell is declared as `1px`, and under a fixed
  layout that is taken literally, so the picture paints over the company name.
* The manifest loads the **report records before the views**: the quotation
  button is written as `%(action_report_quotation_sheet)d`, and that external id
  cannot be resolved until `report/ir_actions_report.xml` has been loaded.
  Reversing the two groups makes the module fail to install.
* The letterhead and the footer are **inline-styled** on purpose. Odoo renders
  `div.header` / `div.footer` as separate documents for wkhtmltopdf, so they
  never see the `<style>` block of the body — a class-based letterhead prints as
  unstyled black text. Do not "clean this up" into CSS classes.
* The paper format (`A4`, top margin 28 mm, sides 0) exists because wkhtmltopdf
  paints the header **inside** the top margin; the band carries its own 8 mm of
  padding so the colour reaches the paper edge.
