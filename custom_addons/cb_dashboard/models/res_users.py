# -*- coding: utf-8 -*-
"""Per-user dashboard preferences."""

import json

from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    #: Stored as JSON text rather than a m2m to ir.ui.menu on purpose: menu
    #: records are recreated on module upgrades, so a relational field would
    #: silently drop a user's pins every time an app was updated. A list of
    #: ids that is validated on read survives that.
    cb_dashboard_favorites_raw = fields.Char(
        string="Dashboard Favourites (raw)", default="[]", copy=False,
    )

    cb_dashboard_favorites = fields.Json(
        string="Dashboard Favourites",
        compute="_compute_cb_dashboard_favorites",
        inverse="_inverse_cb_dashboard_favorites",
    )

    @api.depends("cb_dashboard_favorites_raw")
    def _compute_cb_dashboard_favorites(self):
        for user in self:
            try:
                value = json.loads(user.cb_dashboard_favorites_raw or "[]")
                user.cb_dashboard_favorites = value if isinstance(value, list) else []
            except (ValueError, TypeError):
                user.cb_dashboard_favorites = []

    def _inverse_cb_dashboard_favorites(self):
        for user in self:
            value = user.cb_dashboard_favorites or []
            user.cb_dashboard_favorites_raw = json.dumps(
                [int(v) for v in value if isinstance(v, (int, float, str))
                 and str(v).lstrip("-").isdigit()]
            )

    # A user must be able to read and write their own preference without
    # holding admin rights, so the field joins the self-service allowlist.
    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + [
            "cb_dashboard_favorites", "cb_dashboard_favorites_raw",
        ]

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + [
            "cb_dashboard_favorites", "cb_dashboard_favorites_raw",
        ]
