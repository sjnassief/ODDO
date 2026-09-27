# -*- coding: utf-8 -*-
{
    "name": "CareerBook Theme — Point of Sale",
    "version": "17.0.1.0.0",
    "summary": "Uses the CareerBook wordmark in the Point of Sale header.",
    "description": """
CareerBook POS branding bridge
==============================

The Point of Sale has its own asset bundle, separate from the backend bundle.
This small auto-installed bridge replaces its stock Odoo header logo with the
CareerBook wordmark while leaving the normal Odoo Community attribution in the
product's About screen intact.
    """,
    "author": "CareerBook Co",
    "website": "https://www.careerbookpro.com",
    "category": "Sales/Point of Sale",
    "license": "LGPL-3",
    "depends": ["careerbook_theme", "point_of_sale"],
    "assets": {
        "point_of_sale._assets_pos": [
            "careerbook_theme_pos/static/src/scss/pos_brand.scss",
            "careerbook_theme_pos/static/src/xml/pos_brand.xml",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": True,
}
