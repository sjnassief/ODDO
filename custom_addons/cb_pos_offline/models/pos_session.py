# -*- coding: utf-8 -*-
"""Push the offline configuration into the POS session payload.

The front-end must know its offline policy *before* the network can drop,
so the settings travel with the initial load rather than being fetched on
demand.
"""

from odoo import models


class PosSession(models.Model):
    _inherit = "pos.session"

    def _loader_params_pos_config(self):
        params = super()._loader_params_pos_config()
        fields = params["search_params"].get("fields")
        # An empty `fields` list means "load everything", so there is nothing
        # to extend in that case.
        if fields:
            for extra in (
                "cb_offline_enabled",
                "cb_offline_autosync",
                "cb_offline_retry_seconds",
                "cb_offline_block_close",
                "cb_offline_cache_shell",
            ):
                if extra not in fields:
                    fields.append(extra)
        return params
