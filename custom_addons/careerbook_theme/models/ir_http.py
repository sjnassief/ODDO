# -*- coding: utf-8 -*-
"""Keep Odoo usable when it is served through a cross-site HTTPS iframe.

Problem
-------
In an embedded preview, logging in fails with
``Bad Request — Session expired (invalid CSRF token)``. The credentials are
correct and the POST is well formed; the browser simply never stores the
``session_id`` cookie, so at submit time there is no session for the CSRF
token to belong to. Odoo reports that as a CSRF failure, which points at the
wrong culprit.

Two separate browser rules cause the drop in a cross-site iframe:

1. A cookie with no ``SameSite`` defaults to ``SameSite=Lax`` and is not
   stored cross-site. Fixing that needs ``SameSite=None``, which browsers
   only honour together with ``Secure``.
2. Chrome's third-party cookie restrictions block it even then, unless the
   cookie opts into partitioned storage (CHIPS) via ``Partitioned``.

But those attributes are only correct for the embedded case. ``Partitioned``
in a normal first-party tab scopes the cookie to the top-level site, and some
Safari versions mishandle ``SameSite=None``. Applying them unconditionally
therefore breaks the plain-tab case it was meant to rescue.

Approach
--------
1. Cookie attributes are chosen per request from ``Sec-Fetch-Site``, so the
   embedded case gets ``SameSite=None; Secure; Partitioned`` while a direct
   tab keeps stock behaviour.
2. Because attribute juggling still depends on browser cooperation, a
   fallback restores the session from the ``session_id`` query parameter when
   the cookie is genuinely absent. That makes login work even when the
   browser refuses the cookie outright.

Both behaviours are gated on ``careerbook_theme.embedded_preview`` being
``1`` in System Parameters. They are OFF by default, so a normal deployment
runs exactly like stock Odoo.

Security note
-------------
The query-parameter fallback is a preview affordance, not a production
pattern: a session id in a URL can leak via history, logs and referrers. It
is deliberately opt-in and should stay off outside a disposable preview.
"""

import logging
from urllib.parse import parse_qs

import odoo.http
import odoo.modules.registry
import odoo.tools
from odoo import models

_logger = logging.getLogger(__name__)

_FLAG = "_careerbook_preview_patch"
_PARAM = "careerbook_theme.embedded_preview"

# Resolved once per worker from the DB; None means "not looked up yet".
_enabled_cache = {}


def _preview_enabled(db_name):
    """Read the opt-in flag, cached per database."""
    if db_name in _enabled_cache:
        return _enabled_cache[db_name]

    enabled = False
    try:
        registry = odoo.modules.registry.Registry(db_name)
        with registry.cursor() as cr:
            cr.execute(
                "SELECT value FROM ir_config_parameter WHERE key = %s", (_PARAM,)
            )
            row = cr.fetchone()
            enabled = bool(row) and str(row[0]).strip() in ("1", "true", "True")
    except Exception:
        enabled = False

    _enabled_cache[db_name] = enabled
    return enabled


def _is_secure(environ):
    if environ.get("wsgi.url_scheme") == "https":
        return True
    fwd = environ.get("HTTP_X_FORWARDED_PROTO", "")
    return fwd.split(",")[0].strip().lower() == "https"


def _is_embedded(environ):
    """True when the request comes from a cross-site context (an iframe).

    ``Sec-Fetch-Site`` is sent by all current browsers. ``cross-site`` and
    ``same-site`` both mean a different origin is the top-level document;
    ``none`` (typed in the URL bar) and ``same-origin`` mean first-party.
    """
    return environ.get("HTTP_SEC_FETCH_SITE", "") in ("cross-site", "same-site")


def _relax(cookie):
    low = cookie.lower()
    if "samesite=" not in low:
        cookie += "; SameSite=None"
        low = cookie.lower()
    if "samesite=none" in low and "secure" not in low:
        cookie += "; Secure"
        low = cookie.lower()
    if "samesite=none" in low and "partitioned" not in low:
        cookie += "; Partitioned"
    return cookie


def _patch_application(cls):
    original_call = cls.__call__

    def __call__(self, environ, start_response):
        db_name = None
        try:
            db_name = odoo.tools.config.get("db_name")
        except Exception:
            pass

        active = bool(db_name) and _preview_enabled(db_name)

        if active:
            # Fallback: if the browser withheld the cookie but a session id
            # rode along in the query string, feed it back as a cookie so
            # Odoo resolves the right session (and the CSRF token matches).
            try:
                if "session_id=" not in (environ.get("HTTP_COOKIE") or ""):
                    qs = parse_qs(environ.get("QUERY_STRING") or "")
                    sid = (qs.get("session_id") or [None])[0]
                    if sid and sid.isalnum() and len(sid) <= 80:
                        existing = environ.get("HTTP_COOKIE") or ""
                        joiner = "; " if existing else ""
                        environ["HTTP_COOKIE"] = f"{existing}{joiner}session_id={sid}"
            except Exception:
                _logger.debug("CareerBook: session_id fallback skipped", exc_info=True)

        if not (active and _is_secure(environ) and _is_embedded(environ)):
            return original_call(self, environ, start_response)

        def _start_response(status, headers, exc_info=None):
            try:
                headers = [
                    (name, _relax(value) if name.lower() == "set-cookie" else value)
                    for name, value in headers
                ]
            except Exception:
                _logger.debug("CareerBook: cookie rewrite skipped", exc_info=True)
            return start_response(status, headers, exc_info)

        return original_call(self, environ, _start_response)

    cls.__call__ = __call__
    setattr(cls, _FLAG, True)


_app_cls = getattr(odoo.http, "Application", None)
if _app_cls is not None and not _app_cls.__dict__.get(_FLAG):
    try:
        _patch_application(_app_cls)
        _logger.info(
            "CareerBook: embedded-preview support loaded "
            "(enable with ir.config_parameter %s = 1)", _PARAM
        )
    except Exception:
        _logger.warning("CareerBook: could not load embedded-preview support", exc_info=True)


class IrHttp(models.AbstractModel):
    """Present only so this file is imported with the module."""

    _inherit = "ir.http"
