# -*- coding: utf-8 -*-
"""The money leg: B2B pays the shop back, bank to bank.

Both bank journals belong to the same company, so the settlement is an
``account.payment`` flagged as an **internal transfer** (`is_internal_transfer`
+ `destination_journal_id`): Odoo posts both sides and links them as a pair, and
the cash flow statement shows the move between the two activities instead of a
fictional supplier payment.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

STATE_SELECTION = [
    ('draft', 'Draft'),
    ('posted', 'Posted'),
    ('cancelled', 'Cancelled'),
]


class CbB2bSettlement(models.Model):
    _name = 'cb.b2b.settlement'
    _description = 'Settlement between the B2C and B2B activities'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(string='Reference', default='/', copy=False, readonly=True,
                       required=True, index=True)
    date = fields.Date(string='Date', required=True, tracking=True,
                       default=fields.Date.context_today)
    company_id = fields.Many2one('res.company', string='Company', required=True,
                                 index=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id',
                                  string='Currency', store=True, readonly=True)

    journal_from_id = fields.Many2one(
        'account.journal', string='From bank (B2B)', required=True, check_company=True,
        domain="[('type', 'in', ('bank', 'cash'))]",
        default=lambda self: self._default_journal('cb_b2b_flow.bank_b2b_journal_id'))
    journal_to_id = fields.Many2one(
        'account.journal', string='To bank (B2C)', required=True, check_company=True,
        domain="[('type', 'in', ('bank', 'cash'))]",
        default=lambda self: self._default_journal('cb_b2b_flow.bank_b2c_journal_id'))

    advance_line_ids = fields.One2many(
        'cb.b2b.settlement.line', 'settlement_id', string='Advances settled')
    amount_total = fields.Monetary(string='Total', compute='_compute_amount_total',
                                   store=True, currency_field='currency_id')
    state = fields.Selection(STATE_SELECTION, string='Status', default='draft',
                             required=True, tracking=True, index=True, copy=False)
    payment_id = fields.Many2one('account.payment', string='Internal transfer',
                                 readonly=True, copy=False, check_company=True)
    note = fields.Html(string='Notes')

    @api.model
    def _default_journal(self, param):
        value = self.env['ir.config_parameter'].sudo().get_param(param)
        if value and value.isdigit():
            return int(value)
        return False

    @api.depends('advance_line_ids.amount')
    def _compute_amount_total(self):
        for settlement in self:
            settlement.amount_total = sum(settlement.advance_line_ids.mapped('amount'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'cb.b2b.settlement') or '/'
        return super().create(vals_list)

    @api.constrains('journal_from_id', 'journal_to_id')
    def _check_journals(self):
        for settlement in self.filtered('journal_to_id'):
            if settlement.journal_from_id == settlement.journal_to_id:
                raise ValidationError(_(
                    'The two activities cannot settle through the same journal.'))

    def _check_amounts(self):
        self.ensure_one()
        if not self.advance_line_ids:
            raise UserError(_('Add at least one advance to settle.'))
        for line in self.advance_line_ids:
            if line.amount <= 0:
                raise UserError(_('Settlement amounts must be positive.'))
            # the same advance may appear once per settlement only
        advances = self.advance_line_ids.advance_id
        if len(advances) != len(set(advances.ids)):
            raise UserError(_('An advance appears twice in this settlement.'))

    # ------------------------------------------------------------------ actions
    def action_post(self):
        for settlement in self:
            if settlement.state != 'draft':
                raise UserError(_('Settlement %s is already posted.', settlement.name))
            settlement._check_amounts()
            for line in settlement.advance_line_ids:
                if line.amount - line.advance_id.amount_open > 1e-6:
                    raise UserError(_(
                        'Advance %(name)s has only %(open)s open; the settlement '
                        'asks for %(asked)s.',
                        name=line.advance_id.name,
                        open=line.advance_id.amount_open, asked=line.amount))

            payment = self.env['account.payment'].create({
                'payment_type': 'outbound',
                'partner_type': 'customer',
                'partner_id': settlement.journal_from_id.company_id.partner_id.id,
                'amount': settlement.amount_total,
                'journal_id': settlement.journal_from_id.id,
                'destination_journal_id': settlement.journal_to_id.id,
                'is_internal_transfer': True,
                'date': settlement.date,
                'payment_reference': _('Settlement %s', settlement.name),
                'company_id': settlement.company_id.id,
            })
            payment.action_post()
            settlement.write({'payment_id': payment.id, 'state': 'posted'})

            for advance in settlement.advance_line_ids.advance_id:
                if advance.amount_open <= 1e-6:
                    advance.state = 'settled'
        return True

    def action_cancel(self):
        for settlement in self:
            if settlement.state == 'posted':
                raise UserError(_(
                    'Settlement %s is posted: cancel the internal transfer first.',
                    settlement.name))
            settlement.state = 'cancelled'
        return True

    def action_reset_draft(self):
        self.filtered(lambda s: s.state == 'cancelled').write({'state': 'draft'})
        return True

    def action_view_payment(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Internal transfer'),
            'res_model': 'account.payment',
            'res_id': self.payment_id.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
        }


class CbB2bSettlementLine(models.Model):
    _name = 'cb.b2b.settlement.line'
    _description = 'Settlement line (one advance)'
    _check_company_auto = True

    settlement_id = fields.Many2one('cb.b2b.settlement', string='Settlement',
                                    required=True, ondelete='cascade', index=True)
    advance_id = fields.Many2one('cb.internal.advance', string='Advance',
                                 required=True, ondelete='restrict', check_company=True)
    company_id = fields.Many2one(related='settlement_id.company_id', store=True)
    currency_id = fields.Many2one(related='settlement_id.currency_id', store=True)
    amount = fields.Monetary(string='Amount', currency_field='currency_id', required=True)
    advance_open = fields.Monetary(related='advance_id.amount_open',
                                   string='Open on the advance')
    settlement_state = fields.Selection(related='settlement_id.state',
                                        string='Settlement status', store=True)
