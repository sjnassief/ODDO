# -*- coding: utf-8 -*-
from odoo import _, fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    cb_advance_id = fields.Many2one(
        'cb.internal.advance', string='B2B advance', copy=False, readonly=True,
        index='btree_not_null')

    def action_view_cb_advance(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('B2B advance'),
            'res_model': 'cb.internal.advance',
            'res_id': self.cb_advance_id.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
        }
