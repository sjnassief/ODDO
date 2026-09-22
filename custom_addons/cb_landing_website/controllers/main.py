# -*- coding: utf-8 -*-
"""Deterministic "/" resolution when both cb_landing and website are installed.

See the module description: without this bridge the two sibling Home
controllers are merged in a non-guaranteed order, so which homepage serves
"/" can flip between deploys. Inheriting CbLandingHome *first* pins the
CareerBook landing page at "/".

The route is re-declared with ``website=True`` so that when the landing is
disabled (``cb_landing.enabled = 0``) the fall-through to Website.index()
has ``request.website`` available — without it the fallback crashes with
"AttributeError: 'Request' object has no attribute 'website'". Re-declaring
the route on this class also pins the merged routing (auth, website, …):
the last definer in the merged MRO wins each key, and this class is always
a definer of ``index`` here.
"""

from odoo import http
from odoo.http import request

from odoo.addons.cb_landing.controllers.main import CbLandingHome
from odoo.addons.website.controllers.main import Website


class CbLandingWebsiteHome(CbLandingHome, Website):
    """Single leaf under Home: MRO resolves index() to CbLandingHome."""

    @http.route("/", type="http", auth="public", website=True, sitemap=True)
    def index(self, s_action=None, db=None, **kw):
        return super().index(s_action=s_action, db=db, **kw)
