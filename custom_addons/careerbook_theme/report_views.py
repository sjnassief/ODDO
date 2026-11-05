# -*- coding: utf-8 -*-
"""The views that need ``account``, loaded *only* when it is installed.

Why not simply list them in the manifest?
----------------------------------------
``careerbook_theme`` depends on ``web`` + ``base_setup`` and nothing else, and
the image installs it on a **fresh database** with
``ODOO_INIT_MODULES=base,web,careerbook_theme`` — before ``account`` exists. An
``<xpath>`` record inheriting ``account.report_invoice_document`` cannot be
loaded then: Odoo resolves ``inherit_id`` while reading the data file and dies
with ``External ID not found in the system: account.report_invoice_document``,
which would abort the installation of the theme — that is, the boot.

So the two files stay in the module but **out** of ``data`` (see the manifest)
and are handed to Odoo's own data loader (``odoo.tools.convert``) once
``account`` is installed: from ``post_init_hook`` at install time, and from
``_register_hook`` on every server start, which is what picks them up after
somebody installs Invoicing from Settings → Apps.

Nothing here invents an XML dialect: ``convert_xml_import`` is exactly what
``ir.module.module`` uses to load a manifest's ``data`` list, so the files keep
full ``<record>`` / ``<xpath>`` / ``ref`` / ``noupdate`` semantics, and
re-importing is idempotent (``ir.model.data._load_records`` skips values that
did not change).
"""

import logging

from odoo import tools
from odoo.tools import convert

_logger = logging.getLogger(__name__)

#: Report/invoice views, relative to the module root. NOT in the manifest data.
ACCOUNT_DATA_FILES = (
    'views/report_invoice.xml',
    'views/res_config_settings_views.xml',
)

#: The module whose templates these files extend.
ACCOUNT_MODULE = 'account'


def account_is_installed(env):
    return bool(env['ir.module.module'].sudo().search_count([
        ('name', '=', ACCOUNT_MODULE),
        ('state', '=', 'installed'),
    ]))


def load_account_views(env):
    """Import ``ACCOUNT_DATA_FILES`` when ``account`` is installed.

    :return: how many files were imported (0 when there is nothing to do)
    """
    if not account_is_installed(env):
        _logger.debug(
            "careerbook_theme: %s is not installed — the CareerBook invoice "
            "options stay dormant.", ACCOUNT_MODULE)
        return 0

    imported = 0
    for resource in ACCOUNT_DATA_FILES:
        try:
            with tools.file_open('careerbook_theme/' + resource) as handle:
                convert.convert_xml_import(
                    env, 'careerbook_theme', handle, mode='init',
                    noupdate=False)
            imported += 1
        except Exception:                    # noqa: BLE001 — never break a boot
            _logger.exception(
                "careerbook_theme: could not load %s; the invoice options are "
                "skipped for this run.", resource)
    if imported:
        _logger.info(
            "careerbook_theme: %s invoice view file(s) in sync with %s.",
            imported, ACCOUNT_MODULE)
    return imported
