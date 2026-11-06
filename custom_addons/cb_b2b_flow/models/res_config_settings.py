# -*- coding: utf-8 -*-
"""Where the two activities, the two banks and the B2B shelf are declared."""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    cb_b2b_mode = fields.Selection(
        [('one_company', 'One company, two analytic activities (recommended)'),
         ('two_companies', 'Two real companies (not implemented)')],
        string='Company structure', default='one_company', required=True,
        config_parameter='cb_b2b_flow.mode',
        help='One legal entity and one tax number mean one company in Odoo: a '
             'sale between two companies with the same tax number is VAT on '
             'yourself. The two activities are separated analytically instead.')
    cb_b2b_markup = fields.Float(
        string='Transfer markup (%)', default=0.0,
        config_parameter='cb_b2b_flow.markup',
        help='How much the B2B activity pays over cost when it pulls goods from '
             'the shop. 0 = at cost (no internal profit, no internal VAT).')
    cb_b2b_analytic_b2c_id = fields.Many2one(
        'account.analytic.account', string='B2C activity',
        config_parameter='cb_b2b_flow.analytic_b2c_id')
    cb_b2b_analytic_b2b_id = fields.Many2one(
        'account.analytic.account', string='B2B activity',
        config_parameter='cb_b2b_flow.analytic_b2b_id')
    cb_b2b_source_location_id = fields.Many2one(
        'stock.location', string='Shop location',
        config_parameter='cb_b2b_flow.source_location_id')
    cb_b2b_dest_location_id = fields.Many2one(
        'stock.location', string='B2B location',
        config_parameter='cb_b2b_flow.dest_location_id',
        help='The sub-location the pulled goods sit in, e.g. WH/Stock/التوريدات.')
    cb_b2b_bank_b2c_id = fields.Many2one(
        'account.journal', string='B2C bank journal',
        domain="[('type', 'in', ('bank', 'cash'))]",
        config_parameter='cb_b2b_flow.bank_b2c_journal_id')
    cb_b2b_bank_b2b_id = fields.Many2one(
        'account.journal', string='B2B bank journal',
        domain="[('type', 'in', ('bank', 'cash'))]",
        config_parameter='cb_b2b_flow.bank_b2b_journal_id')

    @api.constrains('cb_b2b_mode')
    def _check_mode(self):
        for settings in self:
            if settings.cb_b2b_mode == 'two_companies':
                raise ValidationError(_(
                    'Two real companies need two tax numbers. Ask for the second '
                    'tax number first, then this module can be extended.'))
