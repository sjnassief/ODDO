# -*- coding: utf-8 -*-
"""Cheque register.

Odoo Community knows nothing about cheques: a post-dated cheque written to a
supplier only exists once it is paid, and a cheque received from a customer
sits outside the books until it clears. Everything here is built around the
one thing that matters operationally — **the due date** — because the workshop
asked exactly that: "we cannot tell when the cheques fall due, nor how much we
have already sent this supplier".

The model is deliberately a register, not a payment engine:

* the money enters the books once, at ``collected``, through a normal
  ``account.payment`` in the bank/cash journal (so the bank reconciliation and
  the cash flow statement keep working);
* ``returned`` cancels that payment and puts the cheque back at ``registered``
  with the reason, instead of leaving a ghost payment behind;
* nothing is ever deleted: cancelled cheques stay visible for the audit.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

STATE_SELECTION = [
    ('draft', 'Draft'),
    ('registered', 'Registered'),
    ('deposited', 'Deposited'),
    ('collected', 'Collected'),
    ('returned', 'Returned'),
    ('cancelled', 'Cancelled'),
]

DUE_STATE_SELECTION = [
    ('not_due', 'Not due'),
    ('due_7', 'Due in 7 days'),
    ('due_30', 'Due in 30 days'),
    ('overdue', 'Overdue'),
    ('closed', 'Closed'),
]


class CbCheque(models.Model):
    _name = 'cb.cheque'
    _description = 'Cheque (incoming / outgoing)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'due_date, id'
    _rec_name = 'name'
    _check_company_auto = True

    name = fields.Char(
        string='Cheque Number', required=True, tracking=True, copy=False,
        help='The number printed on the leaf — not an internal sequence.')
    direction = fields.Selection(
        [('in', 'Incoming (from a customer)'),
         ('out', 'Outgoing (to a supplier)')],
        string='Direction', required=True, default='out', tracking=True, index=True)
    partner_id = fields.Many2one(
        'res.partner', string='Drawer / Beneficiary', required=True,
        tracking=True, index=True)
    partner_type = fields.Selection(
        [('customer', 'Customer'), ('supplier', 'Supplier')],
        compute='_compute_partner_type', store=True, index=True)

    bank_name = fields.Char(string='Bank')
    branch_name = fields.Char(string='Branch')
    account_number = fields.Char(string='Account / IBAN')

    amount = fields.Monetary(
        string='Amount', required=True, tracking=True,
        currency_field='currency_id')
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id',
        string='Currency', store=True, readonly=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, index=True,
        default=lambda self: self.env.company)

    journal_id = fields.Many2one(
        'account.journal', string='Cheque Journal', check_company=True,
        domain="[('type', 'in', ('bank', 'cash'))]",
        help='Journal used to book the money when the cheque is collected. '
             'Leave empty to use the first bank journal of the company.')

    issue_date = fields.Date(
        string='Issue Date', required=True, tracking=True,
        default=fields.Date.context_today)
    due_date = fields.Date(
        string='Due Date', required=True, tracking=True, index=True)

    state = fields.Selection(
        STATE_SELECTION, string='Status', default='draft', required=True,
        tracking=True, index=True, copy=False)
    due_state = fields.Selection(
        DUE_STATE_SELECTION, string='Maturity', compute='_compute_due_state',
        search='_search_due_state')
    days_to_due = fields.Integer(string='Days to Due', compute='_compute_due_state')

    invoice_ids = fields.Many2many(
        'account.move', 'cb_cheque_invoice_rel', 'cheque_id', 'invoice_id',
        string='Invoices',
        domain="[('move_type', 'in', ('out_invoice', 'in_invoice', 'out_refund', 'in_refund')),"
               " ('state', '=', 'posted')]",
        help='The invoices this cheque settles. They are reconciled with the '
             'payment created at "Collected".')

    payment_id = fields.Many2one(
        'account.payment', string='Payment', readonly=True, copy=False,
        check_company=True)
    return_reason = fields.Char(string='Reason (returned / cancelled)')
    note = fields.Html(string='Notes')

    # ------------------------------------------------------------------ compute
    @api.depends('direction')
    def _compute_partner_type(self):
        for cheque in self:
            cheque.partner_type = 'customer' if cheque.direction == 'in' else 'supplier'

    @api.depends('due_date', 'state')
    def _compute_due_state(self):
        today = fields.Date.context_today(self)
        for cheque in self:
            if cheque.state in ('collected', 'cancelled'):
                cheque.due_state = 'closed'
                cheque.days_to_due = 0
                continue
            if not cheque.due_date:
                cheque.due_state = False
                cheque.days_to_due = 0
                continue
            days = (cheque.due_date - today).days
            cheque.days_to_due = days
            if days < 0:
                cheque.due_state = 'overdue'
            elif days <= 7:
                cheque.due_state = 'due_7'
            elif days <= 30:
                cheque.due_state = 'due_30'
            else:
                cheque.due_state = 'not_due'

    def _search_due_state(self, operator, value):
        """Filters that work on the database, not in Python."""
        if operator not in ('=', 'in') or not value:
            raise UserError(_('This filter only supports "is" / "is in".'))
        values = [value] if operator == '=' else list(value)
        today = fields.Date.context_today(self)
        in_7 = fields.Date.add(today, days=7)
        in_30 = fields.Date.add(today, days=30)
        closed = [('state', 'in', ('collected', 'cancelled'))]
        domains = []
        if 'closed' in values:
            domains.append(closed)
        if 'overdue' in values:
            domains.append([('due_date', '<', today),
                            ('state', 'not in', ('collected', 'cancelled'))])
        if 'due_7' in values:
            domains.append([('due_date', '>=', today), ('due_date', '<=', in_7),
                            ('state', 'not in', ('collected', 'cancelled'))])
        if 'due_30' in values:
            domains.append([('due_date', '>', in_7), ('due_date', '<=', in_30),
                            ('state', 'not in', ('collected', 'cancelled'))])
        if 'not_due' in values:
            domains.append([('due_date', '>', in_30),
                            ('state', 'not in', ('collected', 'cancelled'))])
        if not domains:
            return [('id', '=', 0)]
        domain = domains[0]
        for extra in domains[1:]:
            domain = ['|'] + domain + extra
        return domain

    # --------------------------------------------------------------- constraint
    @api.constrains('amount')
    def _check_amount(self):
        for cheque in self:
            if cheque.amount <= 0:
                raise ValidationError(_(
                    'Cheque %s: the amount must be strictly positive.', cheque.name))

    @api.constrains('issue_date', 'due_date')
    def _check_dates(self):
        for cheque in self:
            if cheque.issue_date and cheque.due_date and cheque.due_date < cheque.issue_date:
                raise ValidationError(_(
                    'Cheque %(name)s: the due date (%(due)s) is before the issue '
                    'date (%(issue)s).', name=cheque.name,
                    due=cheque.due_date, issue=cheque.issue_date))

    # ------------------------------------------------------------------ helpers
    def _get_payment_journal(self):
        """The journal the money is booked in when the cheque is collected."""
        self.ensure_one()
        journal = self.journal_id
        if not journal:
            journal = self.env['account.journal'].search([
                ('company_id', '=', self.company_id.id),
                ('type', 'in', ('bank', 'cash')),
            ], limit=1)
        if not journal:
            raise UserError(_(
                'Create a bank or cash journal for %s first: the collected '
                'cheque is booked there.', self.company_id.name))
        return journal

    def _create_payment(self):
        """Post the ``account.payment`` that puts the cheque in the books."""
        self.ensure_one()
        journal = self._get_payment_journal()
        outgoing = self.direction == 'out'
        values = {
            'payment_type': 'outbound' if outgoing else 'inbound',
            'partner_type': 'supplier' if outgoing else 'customer',
            'partner_id': self.partner_id.id,
            'amount': self.amount,
            'journal_id': journal.id,
            'date': fields.Date.context_today(self),
            'payment_reference': _('Cheque %(number)s due %(due)s',
                                   number=self.name, due=self.due_date),
            'company_id': self.company_id.id,
        }
        payment = self.env['account.payment'].with_company(self.company_id).create(values)
        payment.action_post()
        return payment

    def _reconcile_invoices(self, payment):
        """Best effort: tie the payment to the invoices ticked on the cheque."""
        self.ensure_one()
        invoices = self.invoice_ids
        if not invoices or not payment.move_id:
            return
        accounts = ('asset_receivable', 'liability_payable')
        lines = (payment.move_id.line_ids | invoices.line_ids).filtered(
            lambda line: line.account_id.account_type in accounts
            and not line.reconciled)
        if len(lines) < 2:
            return
        try:
            lines.reconcile()
        except Exception:                       # noqa: BLE001 — never block the payment
            self.message_post(body=_(
                'The payment was posted but could not be reconciled '
                'automatically with %s.', ', '.join(invoices.mapped('name'))))

    # ------------------------------------------------------------------ actions
    def action_register(self):
        for cheque in self:
            if cheque.state not in ('draft', 'returned'):
                raise UserError(_('Cheque %s is already registered.', cheque.name))
            cheque.state = 'registered'
        return True

    def action_deposit(self):
        for cheque in self:
            if cheque.direction != 'in':
                raise UserError(_('Only an incoming cheque is deposited in the bank.'))
            if cheque.state != 'registered':
                raise UserError(_('Cheque %s must be registered first.', cheque.name))
            cheque.state = 'deposited'
        return True

    def action_collect(self):
        for cheque in self:
            if cheque.state in ('collected', 'cancelled'):
                raise UserError(_('Cheque %s is closed.', cheque.name))
            if not cheque.journal_id:
                cheque.journal_id = cheque._get_payment_journal()
            payment = cheque._create_payment()
            cheque.write({'payment_id': payment.id, 'state': 'collected'})
            cheque._reconcile_invoices(payment)
        return True

    def action_return(self):
        """The bank bounced it: cancel the payment, keep the cheque."""
        for cheque in self:
            if cheque.state == 'collected' and cheque.payment_id:
                payment = cheque.payment_id
                if payment.state == 'posted':
                    payment.action_draft()
                payment.action_cancel()
            cheque.state = 'returned'
        return True

    def action_cancel(self):
        for cheque in self:
            if cheque.state == 'collected':
                raise UserError(_(
                    'Cheque %s was collected — use "Returned" to reverse it.',
                    cheque.name))
            cheque.state = 'cancelled'
        return True

    def action_reset_draft(self):
        for cheque in self.filtered(lambda c: c.state not in ('collected',)):
            cheque.state = 'draft'
        return True

    def action_view_payment(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Payment'),
            'res_model': 'account.payment',
            'res_id': self.payment_id.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
        }
