# CareerBook — Sales Quotation Sheet

A second, printable quotation for `sale.order`: the **catalogue layout** a
workshop actually sends a customer — one row per line with the picture, the
brand, the quantity, the unit price and the line total, in English, branded
from the company record.

The same order also prints as a **technical offer**: the identical sheet with
every price, the totals and the VAT removed, followed by a page of technical
data per item. One report, two documents, chosen per order — see
[Technical offers](#technical-offers-no-prices).

It sits next to Odoo's own **Quotation / Order** report. Both are bound to
`sale.order`, so both appear in the same Print menu; nothing standard is
modified or replaced.

There are **three** ways to reach it, because the first one is the only one
people look for and it is the one that is easiest to miss:

1. **The buttons in the quotation form** — open a quotation; *Priced Offer* and
   *Technical Offer* sit in the header, next to *Send by Email*. One click
   each, no menu, and each one remembers the choice on the order.
2. **The ⚙ Action menu** on an open quotation, or the *Print* entry of the
   *Action* dropdown in the quotations list — the item is called
   **Quotation Sheet / Technical Offer** — it prints whichever mode the order
   is set to.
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
| Letterhead | A white sheet, not a poster: company logo, name and tagline on the left, the document title with the quotation number, date and validity on the right, and one thin rule under the whole line — all read from **Settings → Companies** |
| Parties | Two ruled columns — **Bill to** (customer name, address, tax ID, phone, e-mail) and **Sale Information** (customer ref., salesperson, payment terms, date, validity, currency) |
| Lines table | **Item no.**, **Item Description** (name, internal reference, short description), **Quantity**, **Unit of measure**, **Brand**, **Price** (before tax), **Total Price**, **Picture** — in that order. On a technical offer the two price columns and the totals disappear | The name is 15 px, quantity and price 14 px, the line total 14.5 px; the picture is a 30 mm thumbnail in a 17 % column |
| Sections | A `line_section` of the order prints as a full-width band, so the catalogue keeps the grouping the salesperson used |
| Words | The total spelled out, full width, directly under the lines |
| Totals | Right aligned under the table, in three rows: **Total untaxed Value**, **Vat Value NN %**, **Total After VAT NN %** |
| Payment terms | The company's sheet notes, as a plain bold heading with the text under it, spanning the page |
| Signatures | Two ruled signature boxes, pinned to the foot of the page |

The body type is 11–15 px (8–9.5 px is unreadable in print) and data rows carry
2.9 mm of vertical padding, so a one-line quotation still reads as a table
rather than a strip of text in a corner. The rows are where the size matters:
the product name is 15 px, its reference 12 px, quantity and unit price 14 px,
the line total 14.5 px, and the grand total 18 px.

The layout is deliberately plain, in the style of Odoo's own quotation block:
white page, one bold section heading with a grey rule under it, a light grey
table header, hairline row separators, and no boxes, no colour bands and no drop
shadows. The only heavy rule on the page underlines the total after VAT, because
that is the number the customer looks for.

### What adapts by itself

* **Brand column** — dropped when no line of the document has a brand.
* **Picture column** — dropped when no line has a picture. When it prints it is
  the widest optional column (17 %, against 19 % for the description), because
  a picture of a machine at 12 % was a stamp: at that width a square thumbnail
  could not exceed ~22 mm whatever cap it carried.
* **One language, English** — every fixed label is printed once, in English,
  whatever the session language is. Product names are printed exactly as
  stored, never translated, so an item stored in Arabic keeps its Arabic name.
* **Page count** — the table header repeats on every page, a row never breaks
  across pages, and the totals and the signature block are kept together.

---

## Technical offers (no prices)

A customer often asks for the specifications first and the price later. That is
the same quotation, so it is the same report: the field **Print as** on the
order (tab *Other Info*, group *Printing*) selects the document.

| | **Priced offer** | **Technical offer** |
| --- | --- | --- |
| Price, Total Price columns | printed | **removed** |
| Amount in words | printed | **removed** |
| Totals block (untaxed / VAT / after VAT) | printed | **removed** |
| Columns | Item no., description, qty, unit, brand, price, total, picture | Item no., description, qty, unit, brand, picture |
| Description column | 19 % | **46 %** — it absorbs the width of the two price columns |
| Picture column | 17 % | 17 % — unchanged, so the two documents look like each other |
| Document title | *Sales Quotation* | *Technical Offer* |
| Annex | none | **Technical Data**, one block per item |

Nothing else changes. The letterhead, the customer, the sale information, the
payment terms, the signatures and the contact line are the same on both, so a
customer who receives the technical offer and later the priced one receives the
same document with the numbers filled in — not two documents that disagree
about the same order.

The technical offer removes the **columns**, not merely their values: a table
with an empty price column tells the customer there is a price he is not being
shown, which is worse than not mentioning money at all.

### Technical specifications

Specifications live on the **product**, in the *Technical Specifications* tab of
the product form: a list of rows, each with a label, a value and an optional
note, in the order they print.

```
Specification          Value
Voltage                220 V / 50 Hz
No-load speed          11,000 rpm
Disc diameter          125 mm          with 3 m cable
```

Why a list and not a rich-text field: a block of HTML prints whatever it is
given, so the alignment depends on how the salesperson pressed Enter and a
table pasted out of a supplier's PDF carries its own fonts and widths into the
page. A list of label/value pairs cannot be malformed, and it is the only shape
that lets every item's block be laid out identically.

They are on the product, not on the order line, because the same pump is quoted
to ten customers and its specifications do not change between them — correct the
product once and every quotation still to be sent is corrected. The order
carries only the *choice* of printing, never a copy of the values.

### The annex

The *Technical Data* annex starts on a page of its own and prints **one block
per item that has specifications**:

* a short letterhead — logo, company, quotation number, date, customer;
* the item number as it appears in the table, its name, its brand and its
  internal reference;
* its description in full (the table on page one cuts descriptions at 160
  characters to keep every row the same height; the annex has no such
  constraint);
* its picture, at up to 34 mm; and
* its specification table.

An item **without** specifications is left out of the annex rather than printed
with an empty table under its heading, and a technical offer whose items all
have none prints no annex page at all. Each block is kept whole — a
specification table split across two pages, with no label repeated at the top
of the second one, is unreadable.

---

## Configuration

**Settings → Sales → Quotation Sheet**

| Setting | Effect |
| --- | --- |
| Show the brand column | Print the brand column (auto-hidden when empty) |
| Show the product picture | Print the picture column (auto-hidden when empty) |
| Sheet notes | The text under the lines: warranty, delivery, payment terms |
| Letterhead tagline | The small line under the company name |

The colours, logo and address are **not** settings of this module: they are
read from **Settings → Companies → *your company***, so a second company prints
its own letterhead from the same database. When a company has no colour set the
module falls back to a navy/red pair (`#1F3864` / `#C00000`) that stays legible
on white.

### Page fit

The sheet is measured, not guessed. A4 is 297 mm, and the paper format takes
10 mm at the top and 10 mm at the bottom, which leaves 277 mm. Measured in a
real Chromium print render: a one-line quotation was ~230 mm before the type
was raised, every further line adds ~13.5 mm, and the signatures follow the
terms after a flat 16 mm of signing space. One to five lines therefore print on
**one** page; the six-line sample measures 306 mm and spills to two. A row is
now taller: the thumbnail is 30 mm and the product name 15 px, so a row with a
picture costs about 36 mm instead of 24 mm — three such lines still fit, six do
not. Measure before promising a page count. If you change the type size or the
row padding, re-measure before trusting those two numbers.

The gap above the signatures used to be computed from the line count
(`34 - 14 x (lines - 1)` mm) to push them towards the page foot. That was
written while the letterhead lived in the page margin and pushed the body down;
with the letterhead in the flow the sheet is ~30 mm shorter, and the same
formula printed as a hole in the middle of the page. It is now a flat 16 mm:
signing space, not a stretched rubber band.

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

Covered: one language per sheet (an Arabic session still prints English, and no
label is printed twice), no stylesheet and no class in the printed document, no
float or grid, the brand/picture columns appearing and disappearing, a line brand
overriding a product brand, the totals matching `sale.order.tax_totals`, an order
with no lines, and a company with no logo, colours or address at all.

---

## Notes

* The module needs no third-party dependency (no OCA `product_brand`, no
  `stock`, no `purchase`).
* Pictures are printed from `image_256`, not `image_1920`: a four-page sheet of
  1920 px PNGs is 4 MB that wkhtmltopdf has to downscale for every row.
* **There is no `<style>` block and there are no CSS classes — everything is an
  inline `style` attribute.** Three attempts at a stylesheet all printed as an
  unstyled sheet on a real server while looking perfect in a browser:
  a `<style>` beside `div.article` is dropped by
  `ir.actions.report._prepare_html` (it keeps only the article element, then
  re-wraps it for wkhtmltopdf); a `<style>` inside the article still came out
  unstyled on a database whose assets had not been rebuilt. (There is also no
  `div.header` any more — see the letterhead note below; a separate header
  document would never have seen the body's styling in any case.)
  Inline declarations travel with the element, so nothing can be dropped.
  `tests/test_prepared_html.py` asserts that no `<style>` and no class survives
  into the printed document.
* **One language, English.** The sheet prints `lbl[...]` as plain strings. It
  used to print Arabic and English on the same line, which in a PDF reads
  "Bill toمقدم إلى" and leaves the customer guessing which word belongs to which
  column. Every label is also written out as a literal in the template, so the
  sheet is reworded by editing the words in one place — no translation files and
  no settings switch.
* Nothing in the sheet is positioned with `float`, and nothing uses flexbox or
  grid: wkhtmltopdf ships WebKit from 2012, where a float paints over its
  neighbour instead of pushing it aside.
* The inner table of the letterhead (logo + name) must **not** be
  `table-layout: fixed`. The logo is sized by height with `width: auto` and a
  `max-width` cap; a fixed cell declared as a percentage is taken literally and
  the picture paints over the company name.
* The manifest loads the **report records before the views**: the quotation
  button is written as `%(action_report_quotation_sheet)d`, and that external id
  cannot be resolved until `report/ir_actions_report.xml` has been loaded.
  Reversing the two groups makes the module fail to install.
* **The letterhead is not a `div.header`, and must not go back to being one.**
  This is the fix behind "the logo runs into the text". Odoo renders
  `div.header` as a *separate document* and wkhtmltopdf paints it over the top
  margin, while the body starts at `margin_top` no matter how tall the header
  actually came out. A logo that makes the header taller than the margin is
  therefore printed on top of the first rows of the sheet — on a customer's
  copy, on "Bill to". No margin value fixes that, because the height depends on
  the logo and the logo is data. The letterhead (logo, company name, tagline,
  title, number, date, validity) and the contact line now live **inside the one
  `div.article`**, in normal block flow: there is no second document left to
  overlap anything. `tests/test_prepared_html.py` asserts that no
  `class="header"` and no `class="footer"` ever comes back.
* The logo is capped in **both** directions: `height: 11mm`, `max-height:
  11mm`, `max-width: 40mm`, `width: auto`. An uncapped logo is what made the
  letterhead outgrow its box in the first place; a 1600 x 400 px picture is
  printed at 40 x 11 mm and moves nothing.
* The paper format is `A4`, 10 mm top and bottom, 0 on the sides, with
  `header_spacing: 0`. The sides are 0 because the sheet's own padding carries
  them: the rules then reach the paper edge while the text stays 8 mm inside
  it. There is no page margin to reserve, because there is no header document
  to reserve it for.
* There are no page numbers. They lived in the `div.footer`, which is the
  separate footer document that went away with the header; a one-page
  quotation does not need "1 / 1" in the corner.
* The line table uses a `<colgroup>`, not a `width` on each `<th>`. Typing the
  percentage on the header cell and switching on `table-layout: fixed` does
  nothing: a fixed layout takes its column widths from the *first* row, and a
  `<th>` holding only a percentage has no preferred width, so all eight columns
  come out equal and "Unit of measure" wraps onto two lines while "Picture"
  floats wide.
* **The `<col>` percentages are computed, not typed.** They are written for the
  eight-column case, and dropping the picture column used to leave the table
  filling only 78 % of the page — a notch on the right that a customer reads as
  a broken layout, not as a narrow table. The template scales the remaining
  columns by `100 / sum`, rounds, and lets the description column absorb the
  rounding, so every combination (8, 7 or 6 columns) adds up to exactly 100.
  Four combinations are asserted in the tests.
