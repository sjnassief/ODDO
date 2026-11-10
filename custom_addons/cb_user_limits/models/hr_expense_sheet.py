# -*- coding: utf-8 -*-
"""Posting an expense without handing out the whole accounting app.

`hr_expense.group_hr_expense_manager` is enough to create, edit and approve an
expense, but **not** to post it: posting an expense sheet creates an
``account.move``, and Odoo only allows that to ``account.group_account_invoice``
("Billing"). Measured, not assumed - a manager without Billing gets

    You are not allowed to create 'Journal Entry' (account.move) records.
    This operation is allowed for the following groups: Invoicing/Billing

The only other way to make it work is to give the manager Billing, which is
read/write/create/delete on *every* journal entry and invoice in the company.
That is a far bigger grant than "post my own expense", so instead this override
elevates the one registered action that converts an approved expense sheet into
its accounting entry, and only for somebody who already holds the expense
manager group.

What stays closed: creating a journal entry by hand, editing a posted one,
posting somebody else's invoice. Those still need Billing, because no other
button goes through this override.
"""

from odoo import models

EXPENSE_MANAGER = 'hr_expense.group_hr_expense_manager'
BILLING = 'account.group_account_invoice'


class HrExpenseSheet(models.Model):
    _inherit = 'hr.expense.sheet'

    def action_sheet_move_create(self):
        """Post the sheet for an expense manager who cannot post journal entries.

        ``sudo()`` here is deliberate and narrow:

        * the caller must hold the expense manager group - this is not a path
          to journal entries for everybody;
        * the method is the one Odoo's own "Post" button calls, so the request
          is still "post this approved expense sheet", not "write any move";
        * the checks in ``_check_can_create_move`` still run (approved state,
          journal, employee e-mail), so the guard rails are intact.

        Users who *do* hold Billing are untouched: they take the normal path.
        """
        if self.env.su:
            return super().action_sheet_move_create()
        user = self.env.user
        if (user.has_group(EXPENSE_MANAGER)
                and not user.has_group(BILLING)):
            return self.sudo().action_sheet_move_create()
        return super().action_sheet_move_create()
