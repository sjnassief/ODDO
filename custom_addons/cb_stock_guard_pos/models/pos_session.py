# -*- coding: utf-8 -*-
"""Ship stock levels and guard settings into the POS front-end at load time.

The POS is an offline-first app: once the session is open it must be able to
answer "is there stock for this?" with no server round-trip. So the numbers
travel with the session payload, and the browser decrements its own copy as
lines are added. The server-side constraints remain the source of truth when
the orders are finally pushed.
"""

from odoo import models

from . import stock_guard as sg


class PosSession(models.Model):
    _inherit = "pos.session"

    def _loader_params_product_product(self):
        """Add the fields the keypad guard needs to every loaded product."""
        params = super()._loader_params_product_product()
        fields = params["search_params"]["fields"]
        for extra in ("type", "free_qty", "qty_available",
                      "cb_allow_negative_stock"):
            if extra not in fields:
                fields.append(extra)
        return params

    def _get_pos_ui_product_product(self, params):
        """Evaluate stock against the POS's own warehouse, not globally.

        A shop selling from its storefront location must not be cleared to
        sell a central-warehouse quantity it cannot physically hand over.
        """
        location = self.config_id.picking_type_id.default_location_src_id
        if location:
            self = self.with_context(location=location.id)
        return super()._get_pos_ui_product_product(params)

    def _pos_ui_models_to_load(self):
        result = super()._pos_ui_models_to_load()
        if "cb.stock.guard.settings" not in result:
            result.append("cb.stock.guard.settings")
        return result

    def _loader_params_cb_stock_guard_settings(self):
        return {}

    def _get_pos_ui_cb_stock_guard_settings(self, params):
        """One small dict of settings, read once per session."""
        guard = self.env["cb.stock.guard"]
        settings = guard._guard_settings()
        return {
            "enabled": settings["enabled"] and settings["check_pos"],
            "level": settings["level"],
            "basis": settings["basis"],
        }
