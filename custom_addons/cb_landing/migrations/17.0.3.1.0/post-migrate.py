# -*- coding: utf-8 -*-
"""Post-migration: heal databases created before this version.

Runs when ``cb_landing`` is updated from any earlier version (17.0.2.x and
below carried the crash-prone login views; the deploy entrypoint updates
this module on every boot, so this is the path that repairs an existing
production database). The heavy lifting — deleting the stale login views
(including website copy-on-write copies) and re-filing the CareerBook
modules out of the theme category so their stylesheets load again — lives
in :func:`odoo.addons.cb_landing.hooks.cleanup_stale_login_views`, which is
idempotent and shared with the post-install hook.

NB: Odoo 17 hands migration scripts a raw cursor (``migrate(cr, version)``)
— the ``env``-first signature only exists from Odoo 18 on — so the
environment is built here explicitly.
"""

import logging

import odoo
from odoo.api import Environment

from odoo.addons.cb_landing.hooks import cleanup_stale_login_views

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = Environment(cr, odoo.SUPERUSER_ID, {})
    cleanup_stale_login_views(env)
