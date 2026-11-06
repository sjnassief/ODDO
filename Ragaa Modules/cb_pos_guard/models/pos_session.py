# -*- coding: utf-8 -*-
"""Two guards on the till.

The workshop closes the till at the end of the day and hands the drawer to the
owner. If the drawer is short by 300 pounds, that is a fact the shop must look
at — not a line the accounting silently balances. The second guard is the one
that eats a workshop's margin without anybody noticing: selling a spare part
below what it cost, because the cashier typed the wrong price.
"""

from odoo import _, models
from odoo.exceptions import UserError

PARAM_TOLERANCE = 'cb_pos_guard.cash_tolerance'


class PosSession(models.Model):
    _inherit = 'pos.session'

    def _cb_cash_tolerance(self):
        """Allowed difference, in company currency. A negative value disables it."""
        value = self.env['ir.config_parameter'].sudo().get_param(PARAM_TOLERANCE, '0')
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

    def _cb_check_cash_difference(self):
        tolerance = self._cb_cash_tolerance()
        if tolerance < 0:
            return
        for session in self:
            # Computed here rather than read from ``cash_register_difference``:
            # that stored field does not depend on the counted amount, so it can
            # still hold the value of the previous count when the till closes.
            difference = (session.cash_register_balance_end_real
                          - session.cash_register_balance_end)
            if abs(difference) > tolerance + 1e-6:
                raise UserError(_(
                    'The drawer of %(session)s is off by %(difference).2f %(currency)s, '
                    'and the allowed difference is %(tolerance).2f.\n'
                    'Count the cash again, or let the manager close the session '
                    '(Settings → Point of Sale → Till guard).',
                    session=session.name,
                    difference=difference,
                    currency=session.currency_id.name,
                    tolerance=tolerance))

    def _validate_session(self, *args, **kwargs):
        self._cb_check_cash_difference()
        return super()._validate_session(*args, **kwargs)
