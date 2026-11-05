# -*- coding: utf-8 -*-
"""No live-chat rule may point at a chatbot.

A rule with a ``chatbot_script_id`` is what starts the bot when a visitor
opens the chat — even when the script itself is archived, the many2one still
resolves. So the link is refused here as well, not only removed by the
install hook. Set ``cb_no_chatbot.allow=1`` to lift the guard.
"""

from odoo import api, models

from ..hooks import chatbots_allowed

_OFF_VALUES = {
    'chatbot_script_id': False,
    'chatbot_only_if_no_operator': False,
}


class ImLivechatChannelRule(models.Model):
    _inherit = 'im_livechat.channel.rule'

    @api.model_create_multi
    def create(self, vals_list):
        if not chatbots_allowed(self.env):
            vals_list = [dict(vals, **_OFF_VALUES) for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not chatbots_allowed(self.env) and (
                'chatbot_script_id' in vals
                or 'chatbot_only_if_no_operator' in vals):
            vals = dict(vals, **_OFF_VALUES)
        return super().write(vals)
