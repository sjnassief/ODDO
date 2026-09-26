# -*- coding: utf-8 -*-
"""Regression tests for the CareerBook asset bundles.

The web client is rendered almost entirely by JavaScript.  If an Owl template
cannot be inherited, Odoo returns 404 for ``web.assets_web.min.js`` and the
otherwise successful login redirect displays an empty white page.

The stylesheet tests below guard a *different* and much louder failure: when
any SCSS in a bundle fails to compile, libsass aborts the whole bundle,
``AssetsBundle.css()`` swallows the exception and serves a stub stylesheet
containing only

    body::before { content: "A css error occured, using an old style ..." }
    css_error_message { content: "<the compiler error>" }

The web client turns that marker into the red *"Style error"* notification
(``web/static/src/core/errors/scss_error_dialog.js``) and — because the real
CSS is simply absent — every page renders completely unstyled.

This is exactly what a single undefined variable did: ``cb_fixes.scss`` read
``$o-onboarding-image-size``, which is contributed by the OPTIONAL
``onboarding`` addon, while ``careerbook_theme`` only depends on ``web`` and
``base_setup``. Any database without ``account``/``calendar``/``payment``
(which are what drag ``onboarding`` in) therefore lost its entire back-office
stylesheet.
"""

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestBackendAssets(TransactionCase):

    def test_backend_templates_can_be_inherited(self):
        """Build static templates exactly as the /web JS asset route does."""
        bundle = self.env["ir.qweb"]._get_asset_bundle(
            "web.assets_web", css=False, js=True
        )

        templates = bundle.xml()

        self.assertIn("CareerBook Platform", templates)
        self.assertIn("Copyright © 2004", templates)
        self.assertIn("Odoo S.A.", templates)
        self.assertIn("GNU LGPL Licensed", templates)
        self.assertIn("not affiliated with, endorsed by, or", templates)
        self.assertNotIn("Odoo Platform — Powered by CareerBook", templates)
        self.assertNotIn("(Community Edition)", templates)


@tagged("post_install", "-at_install")
class TestStylesheetsCompile(TransactionCase):
    """Every bundle a CareerBook stylesheet joins must actually compile."""

    #: Bundles the theme contributes SCSS to, in both text directions.
    BUNDLES = ("web.assets_frontend", "web.assets_backend", "web.assets_web")

    def _assert_bundle_compiles(self, bundle_name, rtl):
        bundle = self.env["ir.qweb"]._get_asset_bundle(
            bundle_name, css=True, js=False, rtl=rtl
        )
        # Force a real compile rather than reusing a cached attachment.
        bundle.css()

        self.assertFalse(
            bundle.css_errors,
            "SCSS compilation failed for %r (rtl=%s). Odoo will serve the "
            "'A css error occured' stub instead of the stylesheet, leaving "
            "every page unstyled.\n\n%s"
            % (bundle_name, rtl, "\n".join(bundle.css_errors)),
        )

    def test_bundles_compile_ltr(self):
        for bundle_name in self.BUNDLES:
            with self.subTest(bundle=bundle_name, rtl=False):
                self._assert_bundle_compiles(bundle_name, rtl=False)

    def test_bundles_compile_rtl(self):
        """Arabic/RTL runs the compiled CSS through rtlcss as a second pass."""
        for bundle_name in self.BUNDLES:
            with self.subTest(bundle=bundle_name, rtl=True):
                self._assert_bundle_compiles(bundle_name, rtl=True)

    def test_brand_styles_reach_the_stylesheet(self):
        """The compiled CSS must actually carry the CareerBook rules.

        A second, quieter failure mode: the Website app strips the assets of
        every module filed under the "Theme" category from website-scoped
        bundles unless it is the site's active ``theme_id``
        (``website/models/ir_asset.py::_get_active_addons_list``). The bundle
        then compiles perfectly — it simply has no CareerBook CSS in it, and
        the login page renders the brand markup completely unstyled.
        """
        bundle = self.env["ir.qweb"]._get_asset_bundle(
            "web.assets_frontend", css=True, js=False
        )
        css = b"".join(a.raw for a in bundle.css()).decode()

        self.assertIn(
            ".o_cb_auth", css,
            "The login screen's stylesheet is missing from web.assets_frontend. "
            "Check that careerbook_theme is NOT filed under the 'Theme' module "
            "category (see cb_landing/hooks.py::_fix_module_categories).",
        )
        self.assertIn(
            "#002244", css, "CareerBook navy is missing from the frontend bundle."
        )


@tagged("post_install", "-at_install")
class TestThemeCategory(TransactionCase):
    """`careerbook_theme` must never be a website-swappable 'theme'."""

    def test_theme_modules_are_not_website_themes(self):
        IrModule = self.env["ir.module.module"].sudo()
        themes = IrModule.search(IrModule.get_themes_domain())

        for name in ("careerbook_theme", "careerbook_theme_website"):
            module = IrModule.search([("name", "=", name)], limit=1)
            if not module:
                continue
            self.assertNotIn(
                module, themes,
                "%s is filed under the 'Theme' category. The Website app "
                "strips such modules' assets from every website bundle it is "
                "not the active theme_id for, which silently removes the "
                "CareerBook stylesheet from the login page and the portal."
                % name,
            )
