# -*- coding: utf-8 -*-
"""Settings UI for the Stock Guard (Settings > Inventory)."""

from odoo import fields, models

from . import stock_guard as sg


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    cb_guard_enabled = fields.Boolean(
        string="Prevent Overselling",
        config_parameter=sg.P_ENABLED,
        default=True,
        help="Stop users from entering a quantity larger than the stock "
             "actually available, at the moment they type it.",
    )
    cb_guard_level = fields.Selection(
        selection=[
            ("block", "Block — refuse the quantity"),
            ("warn", "Warn — show a message but allow it"),
        ],
        string="Enforcement",
        config_parameter=sg.P_LEVEL,
        default="block",
    )
    cb_guard_basis = fields.Selection(
        selection=[
            ("free_qty", "Free To Use (on hand − reserved)"),
            ("qty_available", "On Hand"),
        ],
        string="Quantity Basis",
        config_parameter=sg.P_BASIS,
        default="free_qty",
        help="Free To Use is the safer choice: it excludes stock already "
             "promised to other orders.",
    )
    cb_guard_check_sale = fields.Boolean(
        string="Check Sales Orders",
        config_parameter=sg.P_SALE, default=True,
    )
    cb_guard_check_invoice = fields.Boolean(
        string="Check Invoices",
        config_parameter=sg.P_INVOICE, default=True,
    )
    cb_guard_check_stock = fields.Boolean(
        string="Check Delivery Orders",
        config_parameter=sg.P_STOCK, default=True,
    )
    cb_guard_check_pos = fields.Boolean(
        string="Check Point of Sale",
        config_parameter=sg.P_POS, default=True,
    )
