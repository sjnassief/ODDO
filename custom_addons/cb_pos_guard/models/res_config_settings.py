# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    cb_pos_cash_tolerance = fields.Float(
        string='Allowed cash difference', default=0.0,
        config_parameter='cb_pos_guard.cash_tolerance',
        help='How far the counted drawer may be from the expected amount before '
             'the session refuses to close. 0 = exact. A negative value disables '
             'the check.')
    cb_pos_block_below_cost = fields.Boolean(
        string='Block selling below cost', default=True,
        config_parameter='cb_pos_guard.block_below_cost')
    cb_pos_manager_bypass = fields.Boolean(
        string='Managers may sell below cost', default=True,
        config_parameter='cb_pos_guard.manager_bypass')
