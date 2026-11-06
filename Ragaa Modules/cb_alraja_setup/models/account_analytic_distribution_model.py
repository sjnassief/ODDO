# -*- coding: utf-8 -*-
"""Journal-aware analytic distribution.

Odoo 17 can spread an analytic distribution by partner, partner category,
product, product category, account prefix and company
(``addons/analytic/models/analytic_distribution_model.py:14``) — but **not by
journal**. For a workshop whose two activities are two journals, that is the one
criterion that matters: a line in ``SALB2B`` belongs to B2B, a line in ``POS``
belongs to B2C.

The generic machinery does the rest: ``_get_distribution`` builds its domain from
every key it receives, and ``_create_domain`` is field-agnostic, so adding the
field here and passing ``journal_id`` from the move line is enough.
"""

from odoo import fields, models


class AccountAnalyticDistributionModel(models.Model):
    _inherit = 'account.analytic.distribution.model'

    journal_id = fields.Many2one(
        'account.journal', string='Journal', ondelete='cascade',
        check_company=True,
        help='Distribute to this analytic account every line booked in this '
             'journal. This is what separates the two activities of the shop.')
