# -*- coding: utf-8 -*-
"""Make session cookies survive an HTTPS cross-site iframe.

Odoo writes ``session_id`` with neither ``Secure`` nor ``SameSite``. Browsers
then treat it as ``SameSite=Lax`` and refuse to store it when the page is
embedded in a cross-site iframe over HTTPS — which is how a sandboxed preview
is served. The symptom is a login that looks like it works server-side (the
POST returns 303) but leaves the browser with no session, so the next request
bounces back to the login form, and the following POST fails CSRF validation
with a 400 because the CSRF token has no session to validate against.

Browsers only accept a cross-site cookie when it carries BOTH
``SameSite=None`` and ``Secure``, so this module stamps those two attributes
onto outgoing cookies for secure requests.

Why patch ``set_cookie`` rather than a model hook: Odoo sets the session
cookie on ``request.future_response`` deep inside dispatch, and on freshly
built redirect responses in the error path. Neither passes through
``ir.http._post_dispatch``, so a model-level override silently misses them.
``odoo.http.Response.set_cookie`` is the one chokepoint they all share.

Scope is deliberately narrow — it only ever ADDS attributes, only on HTTPS
requests (direct or via ``X-Forwarded-Proto``), and only when the caller did
not already specify them. Plain HTTP and same-site deployments are untouched,
so stock behaviour is preserved.
"""

import logging

import odoo.http
from odoo import models

_logger = logging.getLogger(__name__)

_FLAG = "_careerbook_samesite_patched"


def _request_is_secure():
    """True when the current request reached us over HTTPS."""
    try:
        request = odoo.http.request
        if request is None:
            return False
        httprequest = getattr(request, "httprequest", None)
        if httprequest is None:
            return False
        if httprequest.scheme == "https":
            return True
        forwarded = httprequest.headers.get("X-Forwarded-Proto") or ""
        return forwarded.split(",")[0].strip().lower() == "https"
    except Exception:
        return False


def _patch_set_cookie(cls):
    """Wrap ``cls.set_cookie`` so cross-site cookies are accepted."""
    original = cls.set_cookie

    def set_cookie(self, key, value="", *args, **kwargs):
        try:
            if _request_is_secure():
                if not kwargs.get("samesite"):
                    kwargs["samesite"] = "None"
                    # SameSite=None is invalid without Secure.
                    kwargs["secure"] = True
                elif str(kwargs.get("samesite")).lower() == "none":
                    kwargs["secure"] = True
        except Exception:
            _logger.debug("CareerBook: cookie attribute patch skipped", exc_info=True)
        return original(self, key, value, *args, **kwargs)

    set_cookie.__wrapped__ = original
    cls.set_cookie = set_cookie
    setattr(cls, _FLAG, True)


# Apply once at import time, to every response class that can emit the
# session cookie (`Response` for normal routes, `FutureResponse` for the
# in-dispatch path used by the login controller).
for _cls_name in ("Response", "FutureResponse"):
    _cls = getattr(odoo.http, _cls_name, None)
    if _cls is not None and not _cls.__dict__.get(_FLAG):
        try:
            _patch_set_cookie(_cls)
            _logger.info("CareerBook: cross-site cookie support enabled on %s", _cls_name)
        except Exception:
            _logger.warning("CareerBook: could not patch %s.set_cookie", _cls_name, exc_info=True)


class IrHttp(models.AbstractModel):
    """Present only so this file is loaded with the module's models."""

    _inherit = "ir.http"
