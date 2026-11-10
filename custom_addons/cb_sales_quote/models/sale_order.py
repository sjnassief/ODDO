# -*- coding: utf-8 -*-
"""The two documents one quotation can print as.

A technical offer and a priced offer are the **same order**. It is the same
pump, the same quantity, the same validity date; the only difference is whether
the customer is shown the prices.

So there is one report, not two, and the order says how to print it. Two
reports would mean two templates to keep in step, and the day one of them gains
a column the two documents disagree about the same order — which is exactly the
kind of disagreement a customer notices.
"""

from odoo import fields, models

#: ``priced`` — the catalogue sheet, with prices and the VAT totals.
#: ``technical`` — the same sheet with the price, total and VAT columns and the
#: totals block removed, plus the *Technical Data* annex.
PRINT_PRICED = 'priced'
PRINT_TECHNICAL = 'technical'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    cb_print_mode = fields.Selection(
        [('priced', 'Priced offer'),
         ('technical', 'Technical offer (no prices)')],
        string='Print as', default=PRINT_PRICED, required=True, copy=True,
        help="Priced offer: the catalogue sheet, with prices and VAT.\n"
             "Technical offer: the same sheet without prices or VAT, followed "
             "by a page of technical data per item.")

    def cb_is_technical(self):
        """The one branch the templates read."""
        self.ensure_one()
        return self.cb_print_mode == PRINT_TECHNICAL

    # ------------------------------------------------------------------
    # The two print buttons
    # ------------------------------------------------------------------
    def _cb_print(self, mode):
        """Remember the choice, then return the sheet's report action.

        The button sets ``cb_print_mode`` before printing *and* the mode is a
        field on the order, so the same button pressed a month later still
        prints the document the customer was sent. A button that printed the
        mode without storing it would flip the document back to *priced* on the
        next print, which is the one mistake this feature must not make.
        """
        self.ensure_one()
        if self.cb_print_mode != mode:
            self.cb_print_mode = mode
        report = self.env.ref('cb_sales_quote.action_report_quotation_sheet')
        return report.report_action(self)

    def action_print_priced_offer(self):
        return self._cb_print(PRINT_PRICED)

    def action_print_technical_offer(self):
        return self._cb_print(PRINT_TECHNICAL)
