# -*- coding: utf-8 -*-
"""Self-heal a database that still carries pre-PR#13 login views.

Background
----------
Before this version the login screen was branded by two views:

    careerbook_theme.cb_login_layout                  (inherits web.login_layout)
    careerbook_theme_website.cb_login_layout_website  (inherits website.login_layout)

The second one xpath'd into markup owned by the Website app
(``//t[@t-call='website.layout']``). When the Website app moved that node —
a website edit (Odoo copy-on-writes website views on edit), a theme, or an
Odoo point release — view combination raised, at render time:

    ValueError: Element '<xpath expr="//t[@t-call='website.layout']">'
    cannot be located in parent view

which is a hard *500: Internal Server Error* on ``/web/login``,
``/web/signup`` and ``/web/reset_password``.

A second, quieter failure mode comes from the module *category*: databases
created before the category fix still file ``careerbook_theme`` under
``Theme/Backend``. The Website app treats every module under the "Theme"
category root as a swappable visual theme and **strips all of its assets
from every website-scoped bundle** unless it is the site's active
``theme_id`` (see ``website/models/ir_asset.py::
_get_active_addons_list``). The login page then renders the CareerBook
markup with no CareerBook stylesheet — a plain, unbranded form. Module
categories are data, so shipping the fix in the manifest alone is not
enough: the record in the database has to be corrected too.

Why a hook / migration is needed
---------------------------------
Odoo removes a module's records when they disappear from its data files, but
only when *that module* is updated. ``cb_landing`` cannot rely on that:
the copy-on-write copies the Website app may have made of the stale views
(``ir.ui.view`` rows carrying a ``website_id`` and the same ``key``) belong
to no module's data records at all, so nothing else would ever clean them
up — and the category fix lives in a different module's manifest.

``cleanup_stale_login_views`` is therefore called from BOTH:

* the ``post_init_hook`` (fresh installs, defensive), and
* ``migrations/17.0.3.1.0/post-migrate.py`` (existing databases being
  updated — including via the deploy entrypoint, which updates the
  CareerBook modules on every boot).

Everything it does is idempotent, so running it twice is harmless.
"""

import logging

_logger = logging.getLogger(__name__)

# Views that are known to break rendering of the auth pages.
_STALE_VIEW_KEYS = [
    "careerbook_theme_website.cb_login_layout_website",
    "careerbook_theme.cb_login_layout",
]

# Modules that must NOT live under the "Theme" category root (see module
# docstring): the Website app strips the assets of every module filed there
# from all website-scoped bundles unless it is the site's active theme.
_NON_THEME_MODULES = [
    "careerbook_theme",
    "careerbook_theme_website",
]


def cleanup_stale_login_views(env):
    """Repair a database that still carries the pre-PR#13 login state.

    * deletes the legacy login-layout views (including any website-specific
      copy-on-write copies, which belong to no module and would otherwise
      never be cleaned up), and
    * re-files the CareerBook theme modules under "Administration" so the
      Website app stops stripping their stylesheets from the login page,
      the landing page and every portal bundle.
    """
    _delete_stale_views(env)
    _fix_module_categories(env)
    _clear_template_cache(env)


def _delete_stale_views(env):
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
        except Exception:  # noqa: BLE001 — never block install/update on cleanup
            _logger.warning(
                "CareerBook: could not remove stale login view %s", key, exc_info=True
            )


def _fix_module_categories(env):
    """Move the CareerBook modules out of the swappable-"theme" category.

    The Website app's ``ir.asset._get_active_addons_list()`` removes the
    assets of every module whose category is the "Theme" root or one of its
    children from all website-scoped asset bundles (unless the module is the
    website's active ``theme_id``). Databases created before the manifests
    were re-categorised keep the old category *in the database* — the
    manifest change alone never reaches them — so the CareerBook CSS simply
    never loads on ``/web/login``. Correcting the record here restores the
    branding without requiring each module to be updated individually.
    """
    try:
        Module = env["ir.module.module"].sudo()
        Category = env["ir.module.category"].sudo()

        # Core ships the root "Administration" category as
        # base.module_category_administration; fall back to a lookup (and
        # worst case creation) so the fix never hard-fails.
        try:
            administration = env.ref("base.module_category_administration")
        except Exception:  # noqa: BLE001 — ref missing on exotic databases
            administration = Category.search(
                [("name", "=", "Administration"), ("parent_id", "=", False)], limit=1
            )
        if not administration:
            administration = Category.create({"name": "Administration"})


        for name in _NON_THEME_MODULES:
            module = Module.search([("name", "=", name)], limit=1)
            if not module or module.category_id == administration:
                continue
            _logger.info(
                "CareerBook: re-filing module %s from '%s' to 'Administration' "
                "(the Website app strips theme-categorised modules' assets "
                "from the login page)",
                name, module.category_id.name or "unset",
            )
            module.category_id = administration
    except Exception:  # noqa: BLE001 — never block install/update on cleanup
        _logger.warning(
            "CareerBook: could not fix module categories", exc_info=True
        )


def _clear_template_cache(env):
    # The combined-template cache holds the broken arch until it is dropped.
    try:
        env.registry.clear_cache("templates")
    except Exception:  # noqa: BLE001
        _logger.debug("CareerBook: template cache clear skipped", exc_info=True)


def post_init_hook(env):
    """Install-time entry point — same healing as the migration."""
    cleanup_stale_login_views(env)
