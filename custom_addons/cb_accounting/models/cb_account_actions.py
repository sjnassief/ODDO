# -*- coding: utf-8 -*-
"""Quick actions available from inside a report.

Everything here returns a **standard Odoo action** rather than writing to the
ledger directly. That is deliberate: creating a journal entry through
`account.move`'s own form keeps every constraint, the balanced-entry check, the
lock-date guard, the audit trail and the access rules in play. A report that
posted entries by itself would be a second, weaker write path into the books.

The one exception is `action_lock_period`, which writes a single date field on
`res.company` — and it is gated on the Accounting Manager group and validated
first.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CbAccountActions(models.AbstractModel):
    _inherit = 'cb.account.report'

    # ==================================================================
    # Drill-through
    # ==================================================================
    @api.model
    def action_open_lines(self, domain, name=None):
        """Open the journal items behind a report figure.

        The domain comes from the client, but it was produced by this module
        and is re-applied by the ORM, which enforces `ir.rule` — unlike the
        report's own SQL. So drill-through is, if anything, stricter than the
        number it came from.
        """
        self._check_access()
        return {
            'type': 'ir.actions.act_window',
            'name': name or _("Journal Items"),
            'res_model': 'account.move.line',
            'views': [[self.env.ref('account.view_move_line_tree').id, 'list'],
                      [False, 'form']],
            'domain': domain or [],
            'context': {
                'create': False,
                'search_default_group_by_move': 1,
            },
        }

    @api.model
    def action_open_record(self, model, res_id, name=None):
        """Open one record's form, editable if the user may edit it."""
        self._check_access()
        if model not in ('account.move', 'account.account', 'res.partner',
                         'account.journal', 'account.tax'):
            raise UserError(_("Unsupported record type: %s", model))
        return {
            'type': 'ir.actions.act_window',
            'name': name or _("Record"),
            'res_model': model,
            'res_id': res_id,
            'views': [[False, 'form']],
            'target': 'current',
        }

    # ==================================================================
    # Creation shortcuts
    # ==================================================================
    @api.model
    def action_new_entry(self):
        """New miscellaneous journal entry."""
        self._check_write_access()
        return {
            'type': 'ir.actions.act_window',
            'name': _("New Journal Entry"),
            'res_model': 'account.move',
            'views': [[False, 'form']],
            'target': 'current',
            'context': {
                'default_move_type': 'entry',
                'view_no_maturity': True,
            },
        }

    @api.model
    def action_new_invoice(self, move_type='out_invoice'):
        self._check_write_access()
        if move_type not in ('out_invoice', 'in_invoice', 'out_refund', 'in_refund'):
            raise UserError(_("Unsupported document type."))
        names = {
            'out_invoice': _("New Customer Invoice"),
            'in_invoice': _("New Vendor Bill"),
            'out_refund': _("New Credit Note"),
            'in_refund': _("New Vendor Credit Note"),
        }
        return {
            'type': 'ir.actions.act_window',
            'name': names[move_type],
            'res_model': 'account.move',
            'views': [[False, 'form']],
            'target': 'current',
            'context': {'default_move_type': move_type},
        }

    @api.model
    def action_register_payment(self):
        """Open the payments list with the create form available."""
        self._check_write_access()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Payments"),
            'res_model': 'account.payment',
            'views': [[False, 'list'], [False, 'form']],
            'target': 'current',
        }

    @api.model
    def action_open_unreconciled(self, account_type='asset_receivable'):
        """Unreconciled items, ready for Odoo's own reconcile action.

        Community has no reconciliation widget (that is Enterprise), but the
        list view's *Reconcile* action on `account.move.line` works, so the
        useful thing this can do is put the accountant in front of exactly the
        right lines.
        """
        self._check_access()
        if account_type not in ('asset_receivable', 'liability_payable'):
            raise UserError(_("Unsupported account type."))
        return {
            'type': 'ir.actions.act_window',
            'name': (_("Unreconciled Receivables")
                     if account_type == 'asset_receivable'
                     else _("Unreconciled Payables")),
            'res_model': 'account.move.line',
            'views': [[self.env.ref('account.view_move_line_tree').id, 'list'],
                      [False, 'form']],
            'domain': [
                ('account_id.account_type', '=', account_type),
                ('reconciled', '=', False),
                ('parent_state', '=', 'posted'),
                ('company_id', 'in', self.env.companies.ids),
            ],
            'context': {'create': False, 'search_default_group_by_partner': 1},
        }

    # ==================================================================
    # Period locking
    # ==================================================================
    @api.model
    def action_lock_period(self, lock_date, lock_type='fiscalyear'):
        """Set a lock date on the active company.

        Refuses to move a lock *backwards*: unlocking a closed period is a
        decision with audit consequences and must be done deliberately in
        Settings, not from a report toolbar.
        """
        self._check_write_access()
        if not self.env.user.has_group('account.group_account_manager'):
            raise UserError(_(
                "Only an Accounting Manager can lock an accounting period."))

        field_by_type = {
            'fiscalyear': 'fiscalyear_lock_date',
            'period': 'period_lock_date',
            'tax': 'tax_lock_date',
        }
        if lock_type not in field_by_type:
            raise UserError(_("Unknown lock type."))

        new_date = fields.Date.to_date(lock_date)
        if not new_date:
            raise UserError(_("Provide a valid lock date."))

        company = self.env.company
        field_name = field_by_type[lock_type]
        current = company[field_name]
        if current and new_date < current:
            raise UserError(_(
                "The %(field)s is already set to %(current)s. Moving a lock "
                "date backwards re-opens a closed period and must be done "
                "from Accounting Settings.",
                field=company._fields[field_name].string or field_name,
                current=current,
            ))

        company.sudo().write({field_name: new_date})
        return {
            'locked': True,
            'lock_type': lock_type,
            'lock_date': fields.Date.to_string(new_date),
        }

    @api.model
    def get_lock_dates(self):
        self._check_access()
        company = self.env.company
        return {
            'fiscalyear_lock_date': fields.Date.to_string(company.fiscalyear_lock_date),
            'period_lock_date': fields.Date.to_string(company.period_lock_date),
            'tax_lock_date': fields.Date.to_string(company.tax_lock_date),
        }
