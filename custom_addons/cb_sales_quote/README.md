# CareerBook — Sales Quotation Sheet · ورقة عرض السعر

A second, printable quotation for `sale.order`: the **catalogue layout** a
workshop actually sends a customer — one row per line with the picture, the
brand, the quantity, the unit price and the line total, in Arabic and English,
branded from the company record.

It sits next to Odoo's own **Quotation / Order** report. Both are bound to
`sale.order`, so both appear in the same Print menu; nothing standard is
modified or replaced.

```
Sales → Orders → Quotations → open a quotation → Print → Quotation Sheet (catalogue)
```

The same sheet is available from the quotation's *Print* button in form view and
from the *Print* action of the list view.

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
* The letterhead and the footer are **inline-styled** on purpose. Odoo renders
  `div.header` / `div.footer` as separate documents for wkhtmltopdf, so they
  never see the `<style>` block of the body — a class-based letterhead prints as
  unstyled black text. Do not "clean this up" into CSS classes.
* The paper format (`A4`, top margin 28 mm, sides 0) exists because wkhtmltopdf
  paints the header **inside** the top margin; the band carries its own 8 mm of
  padding so the colour reaches the paper edge.
