# -*- coding: utf-8 -*-
{
    'name': 'CareerBook Theme — Odoo by CareerBook Co',
    'version': '17.0.1.1.1',
    'summary': 'Modern CareerBook brand identity for the Odoo backend & portal',
    'description': """
CareerBook Theme
================

Re-skins the whole Odoo user interface to the **Career Book** brand book
(Version 3.2, 2026) — navy primary, teal accent, Eurostile-style display type
and a modern, flat, high-contrast layout.

Implements
----------
* **Color system** — Navy ``#002244`` primary, Teal ``#00BFA5`` accent,
  Medium Gray ``#757575`` secondary text, Off-White ``#FAFAFA`` surfaces.
* **Typography** — Saira (closest libre match to *Eurostile Round*) for Latin,
  Cairo for Arabic (the brand book's approved digital fallback for
  *KFGQPC Uthman Taha Naskh*), with brand tracking and RTL rules.
* **Spacing & grid** — the 8px base scale and 1200px desktop container.
* **Brand assets** — the official C-monogram and wordmark, favicon, login
  screen, and "Odoo developed by CareerBook Co" attribution.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Theme/Backend',
    'license': 'LGPL-3',
    'depends': ['web', 'base_setup'],
    'data': [
        'views/webclient_templates.xml',
        'views/login_templates.xml',
        'views/base_setup_settings.xml',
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
            # Removes the hardcoded "Odoo <version> (Community Edition)"
            # string from the About widget's Owl template.
            'careerbook_theme/static/src/xml/cb_settings.xml',
            # Loaded last: corrects layout side effects of the rules above
            # (inherited Arabic line-height breaking fixed-height widgets,
            # stray separator rules, clipped dropdowns). See the file header.
            'careerbook_theme/static/src/scss/cb_fixes.scss',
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
