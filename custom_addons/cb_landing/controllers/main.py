# -*- coding: utf-8 -*-
"""Public routes owned by the landing module.

Only ``/careerbook`` is declared as a real controller route here.

``/`` is deliberately **not** declared as a controller. Both ``web.Home`` and
``website.Website`` already declare ``/``, and Odoo picks the winner by
walking the controller inheritance tree (``_generate_routing_rules``): a third
module declaring ``/`` only wins if it happens to be the last leaf of that
tree. Previous versions of this module tried to guarantee that by inheriting
``website.Website`` — which forced a hard dependency on the whole Website app
and still left the outcome dependent on the installed module set.

Instead, the landing page is injected from ``ir.http._dispatch`` (see
``models/ir_http.py``). Model overrides are combined by Odoo's registry, not
raced for, so the behaviour is deterministic and identical whether or not
``website`` is installed.
"""

import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class CbLandingController(http.Controller):
    """Stable, always-available URL for the landing page itself."""

    @http.route("/careerbook", type="http", auth="public", sitemap=True)
    def landing_direct(self, **kw):
        """Render the pitch even for a signed-in user.

        ``/`` redirects logged-in users to their workspace, so this URL exists
        for linking to the pitch from an email or a signature.
        """
        return request.render(
            "cb_landing.landing_page",
            request.env["ir.http"]._cb_landing_values(),
        )
