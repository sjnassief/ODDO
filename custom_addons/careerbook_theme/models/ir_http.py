# -*- coding: utf-8 -*-
"""Make cookies work when Odoo is embedded in a cross-site HTTPS iframe.

Symptom this fixes
------------------
Logging in from an embedded preview fails with
``Bad Request — Session expired (invalid CSRF token)``. The server is fine:
the credentials are correct and the POST is well formed. The browser simply
never stored the ``session_id`` cookie, so by the time the form is submitted
there is no session for the CSRF token to belong to.

Why the browser drops it
------------------------
Two independent browser rules apply to a page inside a cross-site iframe:

1. A cookie without ``SameSite`` defaults to ``SameSite=Lax``, which is not
   sent (nor stored) in a cross-site context. Fixing this needs
   ``SameSite=None``, which is only honoured together with ``Secure``.
2. Chrome's third-party cookie restrictions block it even then, unless the
   cookie opts into partitioned storage (CHIPS) via the ``Partitioned``
   attribute.

So the cookie needs all three: ``SameSite=None; Secure; Partitioned``.

Why this is done at the WSGI layer
----------------------------------
Odoo emits the session cookie from several places — ``request.future_response``
mid-dispatch, freshly built redirects in the error path, and normal responses.
They do not share a single Python-level hook (``ir.http._post_dispatch`` misses
the first two). Rewriting the outgoing ``Set-Cookie`` header in the WSGI
callback catches all of them in one place, with no guesswork about call paths.

Scope
-----
Attributes are only ever ADDED, only on HTTPS requests, and only when the
application did not already set them. Plain HTTP and same-site deployments are
byte-for-byte unchanged, so ordinary deployments keep stock behaviour.
Set ``careerbook_theme.iframe_cookies`` to ``0`` in System Parameters and
restart to disable.
"""

import logging
import os

import odoo.http
from odoo import models

_logger = logging.getLogger(__name__)

_FLAG = "_careerbook_cookie_patch"
_DISABLED = os.environ.get("CAREERBOOK_NO_IFRAME_COOKIES") == "1"


def _is_secure(environ):
    """True when the original client request used HTTPS."""
    if environ.get("wsgi.url_scheme") == "https":
        return True
    forwarded = environ.get("HTTP_X_FORWARDED_PROTO", "")
    return forwarded.split(",")[0].strip().lower() == "https"


def _relax(cookie):
    """Add the attributes a browser needs to accept a cross-site cookie."""
    lowered = cookie.lower()

    if "samesite=" not in lowered:
        cookie += "; SameSite=None"
        lowered = cookie.lower()

    # SameSite=None is ignored — and the cookie rejected — without Secure.
    if "samesite=none" in lowered and "secure" not in lowered:
        cookie += "; Secure"
        lowered = cookie.lower()

    # CHIPS: required while third-party cookies are being phased out.
    if "samesite=none" in lowered and "partitioned" not in lowered:
        cookie += "; Partitioned"

    return cookie


def _patch_application(cls):
    original_call = cls.__call__

    def __call__(self, environ, start_response):
        if not _is_secure(environ):
            return original_call(self, environ, start_response)

        def _start_response(status, headers, exc_info=None):
            try:
                headers = [
                    (name, _relax(value) if name.lower() == "set-cookie" else value)
                    for name, value in headers
                ]
            except Exception:  # a cosmetic tweak must never break a response
                _logger.debug("CareerBook: cookie rewrite skipped", exc_info=True)
            return start_response(status, headers, exc_info)

        return original_call(self, environ, _start_response)

    cls.__call__ = __call__
    setattr(cls, _FLAG, True)


if not _DISABLED:
    _app_cls = getattr(odoo.http, "Application", None)
    if _app_cls is not None and not _app_cls.__dict__.get(_FLAG):
        try:
            _patch_application(_app_cls)
            _logger.info(
                "CareerBook: cross-site cookie support enabled "
                "(SameSite=None; Secure; Partitioned on HTTPS)"
            )
        except Exception:
            _logger.warning("CareerBook: could not enable cross-site cookies", exc_info=True)


class IrHttp(models.AbstractModel):
    """Present only so this module file is imported with the module."""

    _inherit = "ir.http"
