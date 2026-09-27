# -*- coding: utf-8 -*-
{
    "name": "CareerBook — POS Cashier Discounts",
    "version": "17.0.1.0.0",
    "summary": "Percentage and fixed-amount discounts directly from the POS cashier screen.",
    "description": """
CareerBook POS Cashier Discounts
================================

Adds two cashier-facing controls to Point of Sale:

* **Order discount** — percentage or a fixed amount across the whole ticket.
* **Product discount** — percentage or a fixed amount on the selected line.

No product-form or external-menu workflow is required by the cashier. Global
discounts are represented by hidden, tax-aware negative POS lines so receipts,
invoices and tax totals remain correct. Fixed order discounts are converted to
the equivalent order percentage and distributed by tax group, ensuring that
the entered amount reduces the final ticket total rather than just one tax
category.
    """,
    "author": "CareerBook Co",
    "website": "https://www.careerbookpro.com",
    "category": "Sales/Point of Sale",
    "license": "LGPL-3",
    "depends": ["point_of_sale"],
    "assets": {
        "point_of_sale._assets_pos": [
            "cb_pos_discounts/static/src/scss/pos_discounts.scss",
            "cb_pos_discounts/static/src/js/pos_discounts.js",
            "cb_pos_discounts/static/src/xml/pos_discounts.xml",
        ],
    },
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
    "auto_install": False,
}
