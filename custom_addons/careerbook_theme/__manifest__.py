# -*- coding: utf-8 -*-
{
    'name': 'CareerBook Theme',
    # 17.0.1.1.3 — fixes the site-wide "CSS Error" and keeps the required
    # Odoo copyright/LGPL notice visible in the rebranded About panel:
    #   cb_fixes.scss read `$o-onboarding-image-size`, a variable owned by the
    #   OPTIONAL `onboarding` addon which this module does not depend on. On
    #   every database without account/calendar/payment, libsass aborted the
    #   whole backend bundle, so Odoo served the "A css error occured" stub
    #   and the entire back office rendered unstyled.
    'version': '17.0.1.2.2',
    'summary': 'Modern CareerBook brand identity for the Odoo Community backend & portal',
    'description': """
CareerBook Theme
================

Re-skins the whole Odoo user interface to the **Career Book** brand book
(Version 3.2, 2026) — navy primary, teal accent, Eurostile-style display type
and a modern, flat, high-contrast layout.

Implements
-----------
* **Color system** — Navy ``#002244`` primary, Teal ``#00BFA5`` accent,
  Medium Gray ``#757575`` secondary text, Off-White ``#FAFAFA`` surfaces.
* **Typography** — Saira (closest libre match to *Eurostile Round*) for Latin,
  Cairo for Arabic (the brand book's approved digital fallback for
  *KFGQPC Uthman Taha Naskh*), with brand tracking and RTL rules.
* **Spacing & grid** — the 8px base scale and 1200px desktop container.
* **Brand assets** — the official C-monogram and wordmark, favicon, login
  screen, and factual Odoo Community attribution with a non-affiliation notice.
* **Three document layouts** — *CareerBook Modern* (centred masthead),
  *Compact* (one dense header block, no rules) and *Sidebar* (the logo sits in a
  solid colour block that also carries the page number), next to Odoo's
  Striped / Light / Boxed / Bold, in Settings → Companies → *Configure your
  document layout*. They differ in **structure**, not only in colour, and every
  border stays away from the totals: in a PDF a container border runs straight
  through the amount. 17.0.1.2.1 repairs a QWeb mistake of 17.0.1.2.0 —
  `t-att-style` takes a Python expression, so
  `t-att-style="… {{ company.primary_color }} …"` compiled the CSS as Python and
  the layout preview died with `SyntaxError: invalid decimal literal`;
  interpolation belongs to `t-attf-style`, and `deploy/check_report_views.py`
  now refuses the pattern anywhere under `custom_addons/`. 17.0.1.2.2 repairs
  the next one of the same family: the *Compact* footer put `t-field` on the
  `<td>` itself, and `ir_qweb._compile_directive_field` asserts against that
  (`QWeb widgets do not work correctly on 'td' elements`) — a widget renders
  markup *inside* the node, so the node has to be a `<span>`. The same release
  gives the *Sidebar* header a fixed table layout (a wide logo used to win the
  column and shove the address columns into each other), turns the monogram
  into two letters instead of spilling the company name over the data, and
  stops the totals rule from being printed across the word "Total".
* **Configurable invoices** — nine switches on the company (discount and tax
  columns, line numbers, total in words, payment term note, payment QR code,
  bank account, page numbers, notes) in Settings → Invoicing.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    # NB: NOT under the "Theme" category root (nor any of its children).
    # `website` treats every module whose category resolves under
    # `base.module_category_theme` as a swappable *visual theme*
    # (`ir.module.module.get_themes_domain()`) and its
    # `ir.asset._get_active_addons_list()` override strips the assets of
    # every such module from a website's bundles unless it happens to be
    # that website's selected `theme_id` (see
    # `addons/website/models/ir_asset.py`). Since this module is never
    # assigned as a website's theme, being under "Theme" silently dropped
    # every CareerBook stylesheet — including the login page's — from every
    # frontend/portal page as soon as the `website` app was installed.
    'category': 'Administration',
    'license': 'LGPL-3',
    'depends': ['web', 'base_setup'],
    'data': [
        'views/webclient_templates.xml',
        'views/login_templates.xml',
        'views/base_setup_settings.xml',
        # The three document layouts and their `report.layout` records: pure
        # `web`, so they can load on a database without Invoicing.
        'views/report_layouts.xml',
        # NOT here, on purpose: views/report_invoice.xml and
        # views/res_config_settings_views.xml inherit `account.*` templates and
        # are loaded by report_views.py once `account` is installed. Listing them
        # in `data` would abort the install of this module on the fresh database
        # the image creates (ODOO_INIT_MODULES=base,web,careerbook_theme) with
        # "External ID not found in the system".
    ],
    'post_init_hook': 'post_init_hook',
    'assets': {
        # Brand variables must come FIRST so every `!default` in Odoo core
        # resolves to the CareerBook value.
        'web._assets_primary_variables': [
            (
                'before',
                'web/static/src/scss/primary_variables.scss',
                'careerbook_theme/static/src/scss/cb_variables.scss',
            ),
        ],
        'web._assets_frontend_helpers': [
            (
                'prepend',
                'careerbook_theme/static/src/scss/cb_bootstrap_overridden.scss',
            ),
        ],
        'web.assets_backend': [
            'careerbook_theme/static/src/scss/cb_fonts.scss',
            'careerbook_theme/static/src/scss/cb_backend.scss',
            'careerbook_theme/static/src/scss/cb_rtl.scss',
            # Web client chrome rebranding (tab title, user menu links)
            'careerbook_theme/static/src/js/cb_rebrand.js',
            # Replaces the stock edition heading while retaining Odoo's
            # copyright and GNU LGPL notice in the About widget's Owl template.
            'careerbook_theme/static/src/xml/cb_settings.xml',
            # Loaded last: corrects layout side effects of the rules above
            # (inherited Arabic line-height breaking fixed-height widgets,
            # stray separator rules, clipped dropdowns). See the file header.
            'careerbook_theme/static/src/scss/cb_fixes.scss',
        ],
        # Reports: the bundle compiled for the document layout preview and for
        # the PDF (wkhtmltopdf). `web.assets_backend` is NOT part of it.
        'web.report_assets_common': [
            'careerbook_theme/static/src/scss/cb_report_layouts.scss',
        ],
        'web.assets_frontend': [
            'careerbook_theme/static/src/scss/cb_fonts.scss',
            'careerbook_theme/static/src/scss/cb_frontend.scss',
            'careerbook_theme/static/src/scss/cb_rtl.scss',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
