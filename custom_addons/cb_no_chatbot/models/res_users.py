# -*- coding: utf-8 -*-
"""New users never start the OdooBot onboarding conversation.

``mail_bot`` starts its script as soon as a user's ``odoobot_state`` is
``False`` or ``not_initialized`` — which is exactly what a brand-new user
looks like. Forcing ``disabled`` at creation time keeps OdooBot quiet for
everyone who is added later; existing users are switched off by the install
hook. Set ``cb_no_chatbot.allow=1`` to lift the guard.
"""

from odoo import api, models

from ..hooks import chatbots_allowed


class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.model_create_multi
    def create(self, vals_list):
        # ``odoobot_state`` only exists when the optional `mail_bot` module is
        # installed — a database without it simply skips this.
        if 'odoobot_state' in self._fields and not chatbots_allowed(self.env):
            vals_list = [dict(vals, odoobot_state='disabled')
                         for vals in vals_list]
        return super().create(vals_list)
