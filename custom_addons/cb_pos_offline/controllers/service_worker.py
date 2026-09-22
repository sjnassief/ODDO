# -*- coding: utf-8 -*-
"""Serve the POS service worker.

Why a controller instead of a plain static file
-----------------------------------------------
A service worker may only control pages at or below its own URL path. A file
served from ``/cb_pos_offline/static/...`` is therefore scoped to that
directory and could never intercept requests for ``/pos/ui``. Serving the
same script from the site root gives it root scope, which is what makes an
offline reload of the POS possible at all.

The worker is also served with ``Service-Worker-Allowed: /`` and
``Cache-Control: no-cache`` so browsers pick up a new version on the next
deploy rather than pinning the one they first saw.
"""

import os

from odoo import http
from odoo.http import request
from odoo.modules.module import get_module_path


class CbPosOfflineController(http.Controller):

    @http.route(
        "/cb_pos_offline/service_worker.js",
        type="http", auth="public", methods=["GET"], csrf=False,
    )
    def service_worker(self):
        module_path = get_module_path("cb_pos_offline")
        path = os.path.join(
            module_path, "static", "src", "js", "service_worker.js"
        )
        try:
            with open(path, "rb") as fh:
                content = fh.read()
        except OSError:
            return request.not_found()

        headers = [
            ("Content-Type", "application/javascript; charset=utf-8"),
            # Root scope — without this the browser rejects the registration.
            ("Service-Worker-Allowed", "/"),
            ("Cache-Control", "no-cache, max-age=0"),
        ]
        return request.make_response(content, headers=headers)

    @http.route(
        "/cb_pos_offline/health",
        type="http", auth="public", methods=["GET"], csrf=False,
        save_session=False,
    )
    def health(self):
        """Tiny endpoint the front-end pings to tell a real outage from a
        slow request. ``navigator.onLine`` only reports whether a network
        interface exists — it is true on a wifi with no internet behind it.
        """
        return request.make_response(
            "ok",
            headers=[
                ("Content-Type", "text/plain"),
                ("Cache-Control", "no-store"),
            ],
        )
