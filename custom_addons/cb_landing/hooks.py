# -*- coding: utf-8 -*-
"""Clean up the old, crash-prone login views on existing databases.

Background
----------
Before this version the login screen was branded by two views:

    careerbook_theme.cb_login_layout                  (inherits web.login_layout)
    careerbook_theme_website.cb_login_layout_website  (inherits website.login_layout)

The second one xpath'd into markup owned by the Website app
(``//t[@t-call='website.layout']``). When the Website app moved that node —
a website edit (Odoo copy-on-writes website views on edit), a theme, or an
Odoo point release — view combination raised, at render time:

    ValueError: Element '<xpath expr="//t[@t-call=&#39;website.layout&#39;]">'
    cannot be located in parent view

which is a hard *500: Internal Server Error* on ``/web/login``,
``/web/signup`` and ``/web/reset_password``.

Why a hook is needed
--------------------
Odoo removes a module's records when they disappear from its data files, but
only for the module being updated. A database that already has the bad view
would keep 500-ing until ``careerbook_theme_website`` itself is updated —
and, critically, the copy-on-write copies that the Website app may have made
of it (``ir.ui.view`` rows carrying a ``website_id`` and the same ``key``)
are not attached to any module's data records at all, so nothing would ever
clean those up.

This hook removes both, unconditionally and idempotently, so installing or
updating ``cb_landing`` is on its own enough to fix a broken deployment.
"""

import logging

_logger = logging.getLogger(__name__)

# Views that are known to break rendering of the auth pages.
_STALE_VIEW_KEYS = [
    "careerbook_theme_website.cb_login_layout_website",
    "careerbook_theme.cb_login_layout",
]


def post_init_hook(env):
    """Delete the legacy login-layout views, including website-specific copies."""
    View = env["ir.ui.view"].sudo()

    for key in _STALE_VIEW_KEYS:
        try:
            # `key` catches both the generic view and every website-specific
            # copy the Website app may have COW'd from it.
            views = View.with_context(active_test=False).search([("key", "=", key)])
            if not views:
                continue
            _logger.info(
                "CareerBook: removing %d stale login view(s) for key %s "
                "(cause of the 500 on /web/login)", len(views), key,
            )
            views.unlink()
        except Exception:  # noqa: BLE001 — never block install on cleanup
            _logger.warning(
                "CareerBook: could not remove stale login view %s", key, exc_info=True
            )

    # The combined-template cache holds the broken arch until it is dropped.
    try:
        env.registry.clear_cache("templates")
    except Exception:  # noqa: BLE001
        _logger.debug("CareerBook: template cache clear skipped", exc_info=True)
