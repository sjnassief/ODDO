# -*- coding: utf-8 -*-
from odoo import api, models
from odoo.tools import frozendict


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    @api.depends('account_id', 'partner_id', 'product_id', 'journal_id')
    def _compute_analytic_distribution(self):
        """Odoo's compute, plus the journal, plus invoice product lines.

        Two deliberate differences with the core method:

        * ``journal_id`` is part of the arguments, so a distribution model bound
          to ``SALB2B`` or ``POS`` applies.
        * a **product line of an invoice** gets the distribution too — but only
          when nothing was set on it, so a sale order that already carries an
          analytic account keeps it. Without this the revenue and the cost of
          goods sold would both stay empty and the per-activity P&L would be a
          mirage.
        """
        cache = {}
        for line in self:
            arguments = frozendict({
                'product_id': line.product_id.id,
                'product_categ_id': line.product_id.categ_id.id,
                'partner_id': line.partner_id.id,
                'partner_category_id': line.partner_id.category_id.ids,
                'account_prefix': line.account_id.code,
                'company_id': line.company_id.id,
                'journal_id': line.journal_id.id,
            })
            if arguments not in cache:
                cache[arguments] = self.env[
                    'account.analytic.distribution.model']._get_distribution(arguments)
            value = cache[arguments]
            if not value:
                continue

            is_invoice = line.move_id.is_invoice(include_receipts=True)
            if line.display_type == 'product' and is_invoice:
                if not line.analytic_distribution:
                    line.analytic_distribution = value
            elif line.display_type == 'product' or not is_invoice:
                line.analytic_distribution = value or line.analytic_distribution
