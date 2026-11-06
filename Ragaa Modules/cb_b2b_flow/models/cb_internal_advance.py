# -*- coding: utf-8 -*-
"""The physical leg: B2B pulls goods off the shop shelf.

Same company, so an internal transfer between two locations of the same
warehouse produces **no journal entry and no valuation layer** — the goods have
not left the building. What changes is *where* they sit (`WH/Stock` →
`WH/Stock/التوريدات`) and *how much they are worth at cost*, which is the debt
B2B now carries towards the shop. That debt is settled later, in money, by
`cb.b2b.settlement`.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

STATE_SELECTION = [
    ('draft', 'Draft'),
    ('pulled', 'Pulled (in B2B location)'),
    ('settled', 'Settled'),
    ('cancelled', 'Cancelled'),
]

#: The two activities are analytic accounts; the defaults live in Settings.
PARAM_B2C_ANALYTIC = 'cb_b2b_flow.analytic_b2c_id'
PARAM_B2B_ANALYTIC = 'cb_b2b_flow.analytic_b2b_id'
PARAM_SOURCE_LOCATION = 'cb_b2b_flow.source_location_id'
PARAM_DEST_LOCATION = 'cb_b2b_flow.dest_location_id'
PARAM_BANK_B2C = 'cb_b2b_flow.bank_b2c_journal_id'
PARAM_BANK_B2B = 'cb_b2b_flow.bank_b2b_journal_id'
PARAM_MARKUP = 'cb_b2b_flow.markup'
PARAM_MODE = 'cb_b2b_flow.mode'


class CbInternalAdvance(models.Model):
    _name = 'cb.internal.advance'
    _description = 'Internal stock advance (B2C → B2B)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(string='Reference', default='/', copy=False, readonly=True,
                       required=True, index=True)
    date = fields.Date(string='Date', required=True, tracking=True,
                       default=fields.Date.context_today)
    company_id = fields.Many2one('res.company', string='Company', required=True,
                                 index=True, default=lambda self: self.env.company)

    analytic_from_id = fields.Many2one(
        'account.analytic.account', string='From activity (B2C)',
        default=lambda self: self._default_analytic(PARAM_B2C_ANALYTIC),
        help='The activity handing the goods over — usually الرجاء B2C.')
    analytic_to_id = fields.Many2one(
        'account.analytic.account', string='To activity (B2B)',
        default=lambda self: self._default_analytic(PARAM_B2B_ANALYTIC),
        help='The activity taking the goods — usually الرجاء B2B.')

    source_location_id = fields.Many2one(
        'stock.location', string='From location', required=True, check_company=True,
        default=lambda self: self._default_location(PARAM_SOURCE_LOCATION))
    dest_location_id = fields.Many2one(
        'stock.location', string='To location (B2B)', required=True, check_company=True,
        default=lambda self: self._default_location(PARAM_DEST_LOCATION))

    partner_id = fields.Many2one(
        'res.partner', string='Factory / end customer',
        help='Who the goods are being pulled for. Optional, but it is what makes '
             'the advance traceable when the factory pays months later.')

    line_ids = fields.One2many('cb.internal.advance.line', 'advance_id',
                               string='Lines', copy=True)
    amount_total = fields.Monetary(string='Value at cost', compute='_compute_amounts',
                                   store=True, currency_field='currency_id')
    amount_settled = fields.Monetary(string='Settled', compute='_compute_amounts',
                                     store=True, currency_field='currency_id')
    amount_open = fields.Monetary(string='Open', compute='_compute_amounts',
                                  store=True, currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id',
                                  string='Currency', store=True, readonly=True)

    picking_id = fields.Many2one('stock.picking', string='Transfer', readonly=True,
                                 copy=False, check_company=True)
    settlement_line_ids = fields.One2many('cb.b2b.settlement.line', 'advance_id',
                                          string='Settlement lines', readonly=True)
    state = fields.Selection(STATE_SELECTION, string='Status', default='draft',
                             required=True, tracking=True, index=True, copy=False)
    note = fields.Html(string='Notes')

    # --------------------------------------------------------------- defaults
    @api.model
    def _default_analytic(self, param):
        value = self.env['ir.config_parameter'].sudo().get_param(param)
        return int(value) if value and value.isdigit() else False

    @api.model
    def _default_location(self, param):
        value = self.env['ir.config_parameter'].sudo().get_param(param)
        if value and value.isdigit():
            return int(value)
        if param == PARAM_SOURCE_LOCATION:
            warehouse = self.env['stock.warehouse'].search(
                [('company_id', '=', self.env.company.id)], limit=1)
            return warehouse.lot_stock_id.id
        return False

    # ----------------------------------------------------------------- compute
    @api.depends('line_ids.subtotal', 'settlement_line_ids.amount',
                 'settlement_line_ids.settlement_state')
    def _compute_amounts(self):
        for advance in self:
            total = sum(advance.line_ids.mapped('subtotal'))
            settled = sum(advance.settlement_line_ids.filtered(
                lambda line: line.settlement_state == 'posted').mapped('amount'))
            advance.amount_total = total
            advance.amount_settled = settled
            advance.amount_open = total - settled

    # ----------------------------------------------------------------- create
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'cb.internal.advance') or '/'
        return super().create(vals_list)

    # -------------------------------------------------------------- constraints
    @api.constrains('source_location_id', 'dest_location_id')
    def _check_locations(self):
        for advance in self:
            if advance.source_location_id == advance.dest_location_id:
                raise ValidationError(_(
                    'The B2B location must be different from the shop location.'))

    # ------------------------------------------------------------------ helpers
    def _get_markup(self):
        value = self.env['ir.config_parameter'].sudo().get_param(PARAM_MARKUP, '0')
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

    def _prepare_costs(self):
        """Freeze the cost on every line: the transfer price = cost (+markup)."""
        self.ensure_one()
        markup = 1 + (self._get_markup() / 100.0)
        for line in self.line_ids:
            if not line.unit_cost:
                line.unit_cost = line.product_id.standard_price * markup

    def _create_picking(self):
        self.ensure_one()
        picking_type = self.env['stock.picking.type'].with_context(
            active_test=False).search([
                ('code', '=', 'internal'),
                ('company_id', '=', self.company_id.id),
                ('warehouse_id', '!=', False),
            ], limit=1)
        if not picking_type:
            raise UserError(_(
                'No internal transfer operation type is configured for %s.',
                self.company_id.name))
        return self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': self.source_location_id.id,
            'location_dest_id': self.dest_location_id.id,
            'origin': self.name,
            'cb_advance_id': self.id,
            'partner_id': self.partner_id.id,
            'company_id': self.company_id.id,
            'move_ids': [(0, 0, {
                'name': line.product_id.display_name,
                'product_id': line.product_id.id,
                'product_uom': line.product_uom_id.id,
                'product_uom_qty': line.quantity,
                'location_id': self.source_location_id.id,
                'location_dest_id': self.dest_location_id.id,
            }) for line in self.line_ids],
        })

    # ------------------------------------------------------------------ actions
    def action_pull(self):
        """Validate the internal transfer that moves the goods to the B2B shelf."""
        for advance in self:
            if advance.state != 'draft':
                raise UserError(_('Advance %s was already pulled.', advance.name))
            if not advance.line_ids:
                raise UserError(_('Add at least one product to the advance.'))
            advance._prepare_costs()
            picking = advance._create_picking()
            advance.picking_id = picking.id

            picking.action_confirm()
            picking.action_assign()
            for move in picking.move_ids:
                move.quantity = move.product_uom_qty
                move.picked = True
            result = picking.with_context(skip_sanity_check=True).button_validate()
            if isinstance(result, dict):
                # An extra wizard (backorder / immediate transfer) is only shown
                # when something is missing; the goods must still move.
                picking._action_done()
            if picking.state != 'done':
                raise UserError(_(
                    'The transfer %s was not validated: check the stock available '
                    'in %s.', picking.name, advance.source_location_id.complete_name))
            advance.state = 'pulled'
        return True

    def action_cancel(self):
        for advance in self:
            if advance.state == 'settled':
                raise UserError(_(
                    'Advance %s is already settled.', advance.name))
            if advance.state == 'pulled' and advance.picking_id:
                raise UserError(_(
                    'Advance %s already moved stock. Return the goods with a '
                    'reverse transfer instead of cancelling.', advance.name))
            advance.state = 'cancelled'
        return True

    def action_reset_draft(self):
        for advance in self:
            if advance.state == 'pulled':
                raise UserError(_(
                    'Advance %s moved stock: it cannot go back to draft.', advance.name))
        self.write({'state': 'draft'})
        return True

    def action_create_settlement(self):
        """Open a settlement for what is still open on this advance."""
        self.ensure_one()
        if self.state not in ('pulled',):
            raise UserError(_('Only a pulled advance can be settled.'))
        settlement = self.env['cb.b2b.settlement'].create({
            'advance_line_ids': [(0, 0, {
                'advance_id': self.id,
                'amount': self.amount_open,
            })] if self.amount_open else [],
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Settlement'),
            'res_model': 'cb.b2b.settlement',
            'res_id': settlement.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
        }

    def action_view_picking(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Transfer'),
            'res_model': 'stock.picking',
            'res_id': self.picking_id.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
        }


class CbInternalAdvanceLine(models.Model):
    _name = 'cb.internal.advance.line'
    _description = 'Internal advance line'
    _check_company_auto = True

    advance_id = fields.Many2one('cb.internal.advance', string='Advance',
                                 required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='advance_id.company_id', store=True)
    currency_id = fields.Many2one(related='advance_id.currency_id', store=True)
    product_id = fields.Many2one('product.product', string='Product', required=True,
                                 check_company=True)
    product_uom_id = fields.Many2one(
        'uom.uom', string='Unit', compute='_compute_product_uom', store=True,
        readonly=False, precompute=True)
    quantity = fields.Float(string='Quantity', default=1.0, required=True,
                            digits='Product Unit of Measure')
    unit_cost = fields.Monetary(
        string='Unit cost', currency_field='currency_id',
        help='Filled automatically with the product cost the first time the '
             'advance is pulled; it is frozen afterwards.')
    subtotal = fields.Monetary(string='Subtotal', compute='_compute_subtotal',
                               store=True, currency_field='currency_id')
    standard_cost = fields.Float(related='product_id.standard_price',
                                 string='Current cost', digits='Product Price')

    @api.depends('product_id')
    def _compute_product_uom(self):
        for line in self:
            line.product_uom_id = line.product_id.uom_id

    @api.depends('quantity', 'unit_cost')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = line.quantity * line.unit_cost

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.unit_cost = self.product_id.standard_price
