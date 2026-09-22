# -*- coding: utf-8 -*-
"""Regression tests for the backend asset bundle.

The web client is rendered almost entirely by JavaScript.  If an Owl template
cannot be inherited, Odoo returns 404 for ``web.assets_web.min.js`` and the
otherwise successful login redirect displays an empty white page.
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

        self.assertIn("Odoo Platform — Powered by CareerBook", templates)
        self.assertNotIn("(Community Edition)", templates)
