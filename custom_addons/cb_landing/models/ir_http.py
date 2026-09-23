# -*- coding: utf-8 -*-
"""Serve the CareerBook landing page at ``/`` without owning the ``/`` route.

Why a model override and not a controller
-----------------------------------------
``/`` is already declared by ``web.Home.index`` and — when the Website app is
installed — by ``website.Website.index``. Odoo resolves that by building the
controller inheritance tree and using its *leaf* class
(``odoo.http._generate_routing_rules``). A third module that also declares
``/`` therefore only wins when it happens to be the bottom of that tree, which
depends on which modules are installed and in what order they were imported.

The previous implementation tried to force the issue by inheriting
``website.Website``, which meant:

* a hard dependency on the whole Website app just to show a static page, and
* the landing page silently losing ``/`` again as soon as another module
  extended the chain.

``ir.http._dispatch`` has none of those problems: model overrides are *merged*
by the registry, so every module's version runs, in dependency order, with no
winner-takes-all race. We intercept the request before it reaches whichever
``/`` controller won, and only for the exact path ``/``.

Behaviour
---------
* Anonymous visitor on ``/``      -> the CareerBook landing page.
* Signed-in internal user on ``/``-> ``/web`` (their workspace).
* Signed-in portal user on ``/``  -> ``/web/login_successful``.
* ``cb_landing.enabled = 0``      -> nothing happens; stock Odoo behaviour.

Any unexpected failure falls through to the stock dispatch, so a bug here can
never take the instance down.
"""

import logging
from datetime import date

from odoo import models
from odoo.http import request

_logger = logging.getLogger(__name__)

_PARAM_ENABLED = "cb_landing.enabled"


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _cb_landing_enabled(self):
        """Default ON; any lookup failure falls back to stock behaviour."""
        try:
            value = (
                request.env["ir.config_parameter"]
                .sudo()
                .get_param(_PARAM_ENABLED, "1")
            )
            return str(value).strip() not in ("0", "false", "False")
        except Exception:  # noqa: BLE001 — e.g. no db selected yet
            return False

    def _cb_landing_values(self):
        """Values the template needs. Kept small and all optional."""
        company_name = "CareerBook Co"
        try:
            company = request.env["res.company"].sudo().search([], limit=1)
            if company and company.name:
                company_name = company.name
        except Exception:  # noqa: BLE001
            pass

        return {
            "company_name": company_name,
            "login_url": "/web/login",
            "year": date.today().year,
        }

    # ------------------------------------------------------------------
    # Dispatch hook
    # ------------------------------------------------------------------
    @classmethod
    def _dispatch(cls, endpoint):
        landing = cls._cb_landing_response()
        if landing is not None:
            # `request.render()` returns a lazy QWeb response: the template is
            # only evaluated when the response is flattened. Core's
            # `ir.http._dispatch` does that for controller results, and we are
            # short-circuiting it — so do it here too, otherwise the client
            # gets a 200 with an empty body.
            if getattr(landing, "is_qweb", False):
                landing.flatten()
            return landing
        return super()._dispatch(endpoint)

    @classmethod
    def _cb_landing_response(cls):
        """Return the landing response for ``/``, or None to stay out of the way."""
        try:
            httprequest = request.httprequest
            # Only the bare root, only a normal page load.
            if httprequest.path != "/" or httprequest.method != "GET":
                return None
            # Query-string calls to "/" are used by Odoo's own redirects
            # (e.g. ?db=...); leave those to the stock controller.
            if httprequest.query_string:
                return None
            if not request.db:
                return None

            self = request.env["ir.http"]
            if not self._cb_landing_enabled():
                return None

            # Signed-in users go to work, not to a marketing page.
            uid = request.session.uid
            if uid:
                # Local import: `web` is a dependency, but keep the import
                # cost off the module-load path.
                from odoo.addons.web.controllers.utils import is_user_internal

                if is_user_internal(uid):
                    return request.redirect("/web")
                return request.redirect("/web/login_successful")

            return request.render(
                "cb_landing.landing_page", self._cb_landing_values()
            )
        except Exception:  # noqa: BLE001
            # Never let the front door take the instance down: fall through
            # to whatever Odoo would have done without this module.
            _logger.warning(
                "CareerBook: landing page skipped, serving stock '/'", exc_info=True
            )
            return None
