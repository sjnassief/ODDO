# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Sales Quotation Sheet',
    'version': '17.0.1.1.0',
    'summary': 'عرض سعر بشكل كتالوج: صورة الصنف والبراند والكمية والسعر والإجمالي — عربي/إنجليزي',
    'description': """
CareerBook — Sales Quotation Sheet (ورقة عرض السعر)
===================================================

The stock quotation is a list of descriptions. What a workshop actually sends
the customer is a **catalogue**: a picture of the machine, its brand, how many,
for how much, and a total that the customer can check without a calculator.

This module adds that sheet, and nothing else:

* **One row per line, built like a table** — ``#``, the item, the brand, the
  quantity, the unit price, the total and the product picture. The columns
  collapse when a document has no brands (or no pictures), so a database that
  never used them still prints a clean sheet.
* **The brand** — ``brand_id`` on ``product.template``, copied onto the line
  and editable there (a laptop with two brands is a real case). No dependency
  on OCA's ``product_brand``: a Many2one with a name, a picture and a website
  is all the sheet needs, and it also fills the ``brand`` column of the
  printed table when the product has none.
* **The picture** — the product image, ``image_256``, which is the size the
  sheet prints. ``image_1920`` on a four-page document is 4 MB of PNG that
  wkhtmltopdf has to downscale for every line.
* **One language, English** — every fixed label is printed once, in English,
  whatever the session language is. Product names are printed exactly as stored,
  so an Arabic item stays Arabic and a ``WS-200`` reference stays a reference.
  There is no bilingual mode: two languages on one line collide in a PDF and
  make the customer work out which word belongs to which column.
* **A page that survives a long order** — the table header repeats on every
  page (``thead``), rows never break across a page, pictures are printed at a
  fixed box so a tall image cannot push the totals, and the totals and the
  signature block are printed once, at the end.
* **The numbers a customer checks** — subtotal, discount, VAT (per tax rate),
  the total in figures, the total in Arabic words, the validity date, the
  payment terms and the salesperson.
* **The company's own identity** — logo, colours, address and phone read from
  the company record, so the same module prints for a second company without a
  code change.

It is a *second* report, side by side with Odoo's *Quotation / Order*: the
standard report is what the accountant needs, this one is what the customer
receives. Both are bound to ``sale.order``, so the Print menu offers both.

What it deliberately does not do
--------------------------------
* It does not touch the standard quotation, the invoice or any other report.
* It does not require ``purchase``, ``stock`` or any third-party module.
* It does not write files into the filestore: the picture is read from the
  product record while the HTML is rendered, exactly like Odoo's own reports.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Sales/Sales',
    'license': 'LGPL-3',
    'depends': ['sale_management'],
    'data': [
        'security/ir.model.access.csv',
        # The report *records* must exist before the views that reference them:
        # `views/sale_order_views.xml` resolves %(action_report_quotation_sheet)d,
        # and an external id can only be resolved once the record that carries
        # it has been loaded. Reverse these two groups and the module fails to
        # install with KeyError: ('ir.model.data', …, 'cb_sales_quote.action_…').
        'report/paperformat.xml',
        'report/ir_actions_report.xml',
        'report/report_quotation_sheet.xml',
        'views/product_brand_views.xml',
        'views/product_views.xml',
        'views/sale_order_views.xml',
        'views/res_config_settings_views.xml',
    ],
    # The demo brands are the ones a workshop actually asks for, so the sheet
    # can be tried on a fresh demo database without typing a catalogue first.
    'demo': [
        'demo/demo_data.xml',
    ],
    'assets': {
        # No SCSS on purpose: the sheet is printed by wkhtmltopdf, which reads
        # the stylesheet through the *report* bundle only. The styles live
        # inside the QWeb template (``<style>``), so the report renders even
        # when the asset bundle is not rebuilt yet.
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
