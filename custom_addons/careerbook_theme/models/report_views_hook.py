# -*- coding: utf-8 -*-
"""Load the ``account``-dependent views on every server start.

``account`` is not a dependency of this theme (see
``custom_addons/careerbook_theme/report_views.py`` for why), so its two data
files cannot sit in the manifest. A ``_register_hook`` — the same seam
``cb_dev_guard`` uses for its policy — runs once per registry load, i.e. on
every deploy, after every module's data has been applied: the right moment to
add the invoice options to a database that already has Invoicing.
"""

import logging

from odoo import models

from .. import report_views

_logger = logging.getLogger(__name__)


class CareerBookReportViews(models.AbstractModel):
    _name = 'careerbook_theme.report_views'
    _description = 'CareerBook invoice views (loaded when account is installed)'

    def _register_hook(self):
        result = super()._register_hook()
        try:
            with self.env.cr.savepoint():
                report_views.load_account_views(self.env)
        except Exception:                     # noqa: BLE001 — never break a boot
            _logger.exception(
                "careerbook_theme: the invoice view files could not be loaded; "
                "they are retried on the next start.")
        return result
