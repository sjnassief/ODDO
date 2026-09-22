# -*- coding: utf-8 -*-
"""Allow login when the browser refuses to store the session cookie.

Why this exists
---------------
When Odoo is served inside a cross-site HTTPS iframe (a sandboxed preview),
browsers refuse to store the ``session_id`` cookie. Odoo's CSRF check then
fails — the token is derived from the session id, and with no cookie there is
no session to match — and the user sees:

    Bad Request — Session expired (invalid CSRF token)

Cookie attributes (``SameSite=None; Secure; Partitioned``) are the correct
first remedy and are applied in ``models/ir_http.py``. But whether they are
honoured is entirely up to the browser's third-party-cookie policy, which the
server cannot control or detect. When that policy blocks the cookie outright,
no amount of attribute tuning helps.

This controller removes the dependency: it re-declares ``/web/login`` with
``csrf=False`` and re-implements the check itself, so signing in works
regardless of whether the cookie survived.

Security
--------
This is a PREVIEW AFFORDANCE, not a production pattern. Dropping CSRF on the
login endpoint means a third-party page could submit the login form on a
visitor's behalf (a "login CSRF"), so it is:

  * OFF by default — gated on ``careerbook_theme.embedded_preview`` = ``1``;
  * scoped to ``/web/login`` alone, leaving every other route protected;
  * equivalent to stock Odoo when the flag is unset, because the CSRF check
    is then performed explicitly here.

Do not enable it on a production deployment. Turn it off with:

    ir.config_parameter  careerbook_theme.embedded_preview = 0
"""

import logging

import werkzeug.exceptions

from odoo import http
from odoo.addons.web.controllers.home import Home
from odoo.http import request

_logger = logging.getLogger(__name__)

_PARAM = "careerbook_theme.embedded_preview"


def _preview_enabled():
    """Read the opt-in flag. Any failure means "not a preview" (stay strict)."""
    try:
        value = request.env["ir.config_parameter"].sudo().get_param(_PARAM, "0")
        return str(value).strip() in ("1", "true", "True")
    except Exception:
        return False


class PreviewHome(Home):
    """Re-declare /web/login so CSRF can be waived in a preview only."""

    # NB: only re-declare the keys this override actually needs to change
    # (csrf, sitemap). In particular do NOT re-declare `auth` here: Odoo
    # merges the @route arguments of every class in the controller's MRO,
    # last-writer-wins, and the merged order depends on module import
    # order. Re-declaring auth="none" made this class win over website's
    # auth="public" whenever the import order put it last — and a
    # `/web/login` served with auth="none" + website=True binds
    # request.website to a uid=None environment before the controller sets
    # the public user, which 403s the whole login page (AccessError on
    # model website). With auth left untouched the value is decided by
    # web/auth_signup/website alone, whose relative order is fixed by
    # their dependency chain.
    @http.route("/web/login", csrf=False, sitemap=False)
    def web_login(self, redirect=None, **kw):
        if request.httprequest.method == "POST" and not _preview_enabled():
            # Outside a preview, reproduce the protection the route just
            # opted out of, matching stock Odoo's behaviour and message.
            token = request.params.get("csrf_token")
            if not request.validate_csrf(token):
                _logger.warning(
                    "CSRF validation failed on path '%s'", request.httprequest.path
                )
                raise werkzeug.exceptions.BadRequest(
                    "Session expired (invalid CSRF token)"
                )

        return super().web_login(redirect=redirect, **kw)
