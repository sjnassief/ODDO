# -*- coding: utf-8 -*-
"""Chatbot scripts are born archived and cannot be reactivated.

The scripts themselves are never deleted — archiving them keeps every step,
answer, operator and past conversation in the database, and only takes them
out of service. Set ``cb_no_chatbot.allow=1`` to lift the guard.
"""

from odoo import api, models

from ..hooks import chatbots_allowed


class ChatbotScript(models.Model):
    _inherit = 'chatbot.script'

    @api.model_create_multi
    def create(self, vals_list):
        if not chatbots_allowed(self.env):
            # a script created through an import, a demo file or the UI would
            # start answering visitors immediately: keep it archived
            vals_list = [dict(vals, active=False) for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not chatbots_allowed(self.env) and vals.get('active'):
            vals = dict(vals, active=False)
        return super().write(vals)
