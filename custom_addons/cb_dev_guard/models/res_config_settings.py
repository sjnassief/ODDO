# -*- coding: utf-8 -*-
"""What the Settings page shows a limited administrator.

Two numbers on that page are computed with ``sudo`` on purpose in Odoo
(``addons/base_setup/models/res_config_settings.py``), so they ignore the
record rule that hides the technical administrator:

    active_user_count = self.env['res.users'].sudo().search_count(
        [('share', '=', False)])

The customer sees "2 Active Users" for a database with one. The count is
recomputed here without the technical administrator, and only for the
accounts that are not technical administrators themselves.
"""

from odoo import api, models

from .cb_tech_admin import TECH_ADMIN_LOGIN, is_tech_admin


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    @api.depends('company_id')
    def _compute_active_user_count(self):
        # ``active_user_count`` lives in `base_setup`, which is auto-installed
        # with every database; when it is absent this method is never called.
        try:
            super()._compute_active_user_count()
        except AttributeError:
            return
        if is_tech_admin(self.env):
            return
        count = self.env['res.users'].sudo().search_count([
            ('share', '=', False),
            ('login', 'not ilike', TECH_ADMIN_LOGIN),
        ])
        for record in self:
            record.active_user_count = count
