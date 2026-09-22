# -*- coding: utf-8 -*-
"""Serve the CareerBook landing page at ``/``.

Design decisions
----------------
*Why override ``/`` instead of using the Website builder?* The ``website``
module is heavy (it pulls in the editor, themes and a page tree) and this
deployment runs on small instances. A single QWeb template on a controller
costs nothing at runtime and stays fully under version control.

*Why does a signed-in user skip it?* A landing page is for visitors. Making
staff click through a marketing page every morning would be a daily tax on
the people who actually use the system, so authenticated internal users are
sent straight to their workspace.

*Why is it switchable?* ``cb_landing.enabled = 0`` restores stock behaviour
without an uninstall, so a deployment can turn the page off in seconds if it
is ever in the way.
"""

import logging

from odoo import http
from odoo.http import request
from odoo.addons.web.controllers.home import Home
from odoo.addons.web.controllers.utils import is_user_internal

_logger = logging.getLogger(__name__)

_PARAM_ENABLED = "cb_landing.enabled"


class CbLandingHome(Home):

    # ------------------------------------------------------------------
    def _landing_enabled(self):
        """Default ON; any lookup failure falls back to stock behaviour."""
        try:
            value = request.env["ir.config_parameter"].sudo().get_param(
                _PARAM_ENABLED, "1"
            )
            return str(value).strip() not in ("0", "false", "False")
        except Exception:  # noqa: BLE001 — e.g. no db selected yet
            return False

    def _is_logged_in(self):
        try:
            return bool(request.session.uid)
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------------
    @http.route("/", type="http", auth="public", website=False, sitemap=True)
    def index(self, s_action=None, db=None, **kw):
        # No database selected (or db manager in play) — let core decide.
        if not request.db or not self._landing_enabled():
            return super().index(s_action=s_action, db=db, **kw)

        # Signed-in users go to work, not to a marketing page.
        if self._is_logged_in():
            uid = request.session.uid
            if is_user_internal(uid):
                return request.redirect("/web")
            return request.redirect("/web/login_successful")

        return request.render("cb_landing.landing_page", self._landing_values())

    @http.route("/careerbook", type="http", auth="public", sitemap=True)
    def landing_direct(self, **kw):
        """Stable URL for the page itself.

        Useful for linking to the pitch from an email or a signature even
        when the reader is already logged in (``/`` would redirect them).
        """
        return request.render("cb_landing.landing_page", self._landing_values())

    # ------------------------------------------------------------------
    def _landing_values(self):
        """Values the template needs. Kept small and all optional."""
        company = None
        try:
            company = request.env["res.company"].sudo().search([], limit=1)
        except Exception:  # noqa: BLE001
            pass

        return {
            "company_name": (company and company.name) or "CareerBook Co",
            "login_url": "/web/login",
            "year": self._current_year(),
        }

    def _current_year(self):
        from datetime import date
        return date.today().year
