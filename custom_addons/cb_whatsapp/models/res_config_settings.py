# -*- coding: utf-8 -*-
"""WhatsApp settings (Settings > General Settings > CareerBook WhatsApp)."""

from odoo import fields, models

P_LOG_CHATTER = "cb_whatsapp.log_chatter"
P_LOG_CALLS = "cb_whatsapp.log_calls"
P_OPEN_MODE = "cb_whatsapp.open_mode"


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    cb_whatsapp_log_chatter = fields.Boolean(
        string="Log WhatsApp messages in the chatter",
        config_parameter=P_LOG_CHATTER,
        default=True,
        help="Keeps the follow-up history complete even though the "
             "conversation itself happens in WhatsApp.",
    )
    cb_whatsapp_log_calls = fields.Boolean(
        string="Log calls in the chatter",
        config_parameter=P_LOG_CALLS,
        default=True,
    )
    cb_whatsapp_open_mode = fields.Selection(
        selection=[
            ("new_tab", "New browser tab"),
            ("same_tab", "Same tab"),
        ],
        string="Open WhatsApp in",
        config_parameter=P_OPEN_MODE,
        default="new_tab",
        help="WhatsApp Web cannot be embedded inside Odoo — Meta blocks it "
             "with X-Frame-Options. A new tab keeps your Odoo record open "
             "behind it, which is usually what you want.",
    )

    cb_whatsapp_account_id = fields.Many2one(
        "cb.whatsapp.account",
        string="Cloud API Account",
        help="Optional. Leave empty to use WhatsApp deep links, which need "
             "no Meta account.",
    )
