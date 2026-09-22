# -*- coding: utf-8 -*-
"""Per-till offline settings."""

from odoo import api, fields, models


class PosConfig(models.Model):
    _inherit = "pos.config"

    cb_offline_enabled = fields.Boolean(
        string="Offline Mode",
        default=True,
        help="Keep this till selling during an internet outage. Orders are "
             "stored in the browser and pushed automatically when the "
             "connection returns.",
    )
    cb_offline_autosync = fields.Boolean(
        string="Automatic Resync",
        default=True,
        help="Retry queued orders on their own, instead of waiting for the "
             "cashier to click the sync indicator.",
    )
    cb_offline_retry_seconds = fields.Integer(
        string="Retry Every (s)",
        default=15,
        help="Starting delay between retries. It backs off automatically up "
             "to 5 minutes so a long outage does not hammer the network.",
    )
    cb_offline_block_close = fields.Boolean(
        string="Block Closing With Unsynced Orders",
        default=True,
        help="Prevents ending a session while orders are still queued in the "
             "browser — closing would strand that revenue.",
    )
    cb_offline_cache_shell = fields.Boolean(
        string="Cache POS For Offline Reload",
        default=True,
        help="Registers a service worker that stores the POS interface in "
             "the browser, so reloading the page during an outage still "
             "opens a working till.",
    )


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    pos_cb_offline_enabled = fields.Boolean(
        related="pos_config_id.cb_offline_enabled", readonly=False,
    )
    pos_cb_offline_autosync = fields.Boolean(
        related="pos_config_id.cb_offline_autosync", readonly=False,
    )
    pos_cb_offline_retry_seconds = fields.Integer(
        related="pos_config_id.cb_offline_retry_seconds", readonly=False,
    )
    pos_cb_offline_block_close = fields.Boolean(
        related="pos_config_id.cb_offline_block_close", readonly=False,
    )
    pos_cb_offline_cache_shell = fields.Boolean(
        related="pos_config_id.cb_offline_cache_shell", readonly=False,
    )
