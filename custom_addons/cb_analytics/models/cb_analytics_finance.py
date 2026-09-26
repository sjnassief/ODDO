# -*- coding: utf-8 -*-
"""Finance tab and the POS tab.

Finance puts revenue, cost of sales and margin on one axis and adds the two
cash questions: is the money being collected, and how much is at risk.
"""

from odoo import _, fields, models
from odoo.tools import float_round


class CbAnalyticsFinance(models.AbstractModel):
    _inherit = 'cb.analytics'

    # ==================================================================
    # Finance
    # ==================================================================
    def _cb_section_finance(self, opts):
        return {
            'margin': self._cb_margin_totals(opts),
            'flow': self._cb_revenue_vs_spend(opts),
            'receivable_ageing': self._cb_receivable_ageing(opts, 'asset_receivable'),
            'payable_ageing': self._cb_receivable_ageing(opts, 'liability_payable'),
            'collection': self._cb_collection_stats(opts),
            'payment_states': self._cb_payment_state_mix(opts),
            'top_expense_accounts': self._cb_expense_accounts(opts),
        }

    def _cb_revenue_vs_spend(self, opts):
        """Revenue and supplier spend on one timeline.

        Two separate queries unioned in SQL rather than joined in Python, so a
        bucket with revenue but no bills (or the reverse) still lines up.
        """
        bucket_in = self._cb_bucket_expr(opts['granularity'],
                                         "COALESCE(m.invoice_date, m.date)")
        where, params = self._cb_invoice_domain_sql(
            opts, ('out_invoice', 'out_refund', 'in_invoice', 'in_refund'))
        self.env.cr.execute("""
            SELECT {bucket} AS bucket,
                   SUM(CASE WHEN m.move_type IN ('out_invoice', 'out_refund')
                            THEN -l.balance ELSE 0.0 END) AS revenue,
                   SUM(CASE WHEN m.move_type IN ('in_invoice', 'in_refund')
                            THEN l.balance ELSE 0.0 END)  AS spend
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
             GROUP BY 1
             ORDER BY 1
        """.format(bucket=bucket_in, where=where), params)
        series = self._cb_fill_series(self.env.cr.dictfetchall(), opts,
                                      ['revenue', 'spend'])
        for point in series:
            point['net'] = float_round(point['revenue'] - point['spend'],
                                       precision_digits=2)
        return series

    def _cb_collection_stats(self, opts):
        """Is the money actually arriving?

        *Collection rate* is the share of the period's invoiced value that has
        since been settled. It is deliberately computed on invoices **raised**
        in the period, so a recent month legitimately shows a lower rate —
        that is the payment-term lag, not a collections failure.
        """
        where, params = self._cb_invoice_domain_sql(opts, ('out_invoice',))
        self.env.cr.execute("""
            SELECT COALESCE(SUM(m.amount_total_signed), 0.0)    AS invoiced,
                   COALESCE(SUM(m.amount_residual_signed), 0.0) AS outstanding,
                   COUNT(*)                                     AS invoices,
                   COUNT(*) FILTER (WHERE m.payment_state IN ('paid', 'in_payment',
                                                              'reversed'))
                                                                AS settled
              FROM account_move m
             WHERE {where}
        """.format(where=where), params)
        row = self.env.cr.dictfetchone() or {}
        invoiced = row.get('invoiced') or 0.0
        outstanding = row.get('outstanding') or 0.0
        collected = invoiced - outstanding

        # Average days-to-pay across the whole ledger, not per partner.
        self.env.cr.execute("""
            SELECT AVG(GREATEST((fr.paid_on - COALESCE(m.invoice_date, m.date))::int, 0))
                       AS days
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN account_account a ON a.id = l.account_id
              JOIN (
                    SELECT full_reconcile_id, MAX(date) AS paid_on
                      FROM account_move_line
                     WHERE full_reconcile_id IS NOT NULL
                     GROUP BY full_reconcile_id
                   ) fr ON fr.full_reconcile_id = l.full_reconcile_id
             WHERE m.state = 'posted'
               AND m.move_type = 'out_invoice'
               AND m.company_id IN %s
               AND a.account_type = 'asset_receivable'
               AND l.full_reconcile_id IS NOT NULL
               AND COALESCE(m.invoice_date, m.date) BETWEEN %s AND %s
        """, [tuple(opts['company_ids']), opts['date_from'], opts['date_to']])
        days_row = self.env.cr.dictfetchone() or {}

        return {
            'invoiced': float_round(invoiced, precision_digits=2),
            'collected': float_round(collected, precision_digits=2),
            'outstanding': float_round(outstanding, precision_digits=2),
            'rate': float_round(collected / invoiced * 100.0, precision_digits=1)
                    if invoiced else 0.0,
            'invoices': row.get('invoices') or 0,
            'settled': row.get('settled') or 0,
            'avg_days_to_pay': float_round(days_row.get('days') or 0.0,
                                           precision_digits=1),
        }

    def _cb_payment_state_mix(self, opts):
        """Breakdown of the period's invoices by payment state."""
        where, params = self._cb_invoice_domain_sql(opts, ('out_invoice',))
        self.env.cr.execute("""
            SELECT COALESCE(m.payment_state, 'not_paid') AS state,
                   COUNT(*)                              AS invoices,
                   COALESCE(SUM(m.amount_total_signed), 0.0) AS amount
              FROM account_move m
             WHERE {where}
             GROUP BY 1
             ORDER BY 3 DESC
        """.format(where=where), params)
        labels = {
            'not_paid': _("Not paid"),
            'in_payment': _("In payment"),
            'paid': _("Paid"),
            'partial': _("Partially paid"),
            'reversed': _("Reversed"),
            'invoicing_legacy': _("Legacy"),
            'blocked': _("Blocked"),
        }
        return [{
            'key': r['state'],
            'label': labels.get(r['state'], r['state']),
            'invoices': r['invoices'],
            'amount': float_round(r['amount'] or 0.0, precision_digits=2),
        } for r in self.env.cr.dictfetchall()]

    def _cb_expense_accounts(self, opts):
        """Where the spend lands in the chart of accounts.

        Grouped by account rather than by product, because that is the view
        that reconciles against the P&L.
        """
        where, params = self._cb_invoice_domain_sql(
            opts, ('in_invoice', 'in_refund'))
        self.env.cr.execute("""
            SELECT a.id AS res_id, SUM(l.balance) AS revenue
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN account_account a ON a.id = l.account_id
             WHERE {where}
               AND l.display_type = 'product'
             GROUP BY a.id
             ORDER BY 2 DESC
             LIMIT %s
        """.format(where=where), params + [opts['limit']])
        return self._cb_label_rows(self.env.cr.dictfetchall(), 'account.account')

    # ==================================================================
    # Point of Sale
    # ==================================================================
    def _cb_section_pos(self, opts):
        """POS is measured on its own orders, not on invoices.

        Most POS receipts are never invoiced, so reading POS takings out of
        ``account.move`` would report close to zero. This tab therefore breaks
        the invoice-based rule that governs the rest of the dashboard, and
        says so in the UI.
        """
        if not self._cb_has_model('pos.order'):
            return {}
        return {
            'summary': self._cb_pos_summary(opts),
            'trend': self._cb_pos_trend(opts),
            'by_hour': self._cb_pos_by_hour(opts),
            'top_products': self._cb_pos_products(opts),
            'by_cashier': self._cb_pos_by(opts, 'user_id', 'res.users'),
            'by_config': self._cb_pos_by(opts, 'config_id', 'pos.config'),
            'payment_methods': self._cb_pos_payment_methods(opts),
        }

    def _cb_pos_domain(self, opts):
        """Paid/posted/invoiced POS orders in the window."""
        where = """
            o.state IN ('paid', 'done', 'invoiced')
            AND o.company_id IN %s
            AND o.date_order::date BETWEEN %s AND %s
        """
        return where, [tuple(opts['company_ids']), opts['date_from'],
                       opts['date_to']]

    def _cb_pos_summary(self, opts):
        where, params = self._cb_pos_domain(opts)
        self.env.cr.execute("""
            SELECT COUNT(*)                          AS orders,
                   COALESCE(SUM(o.amount_total), 0.0) AS takings,
                   COUNT(DISTINCT o.session_id)      AS sessions,
                   COUNT(DISTINCT o.partner_id)      AS customers
              FROM pos_order o
             WHERE {where}
        """.format(where=where), params)
        row = self.env.cr.dictfetchone() or {}
        orders = row.get('orders') or 0
        takings = row.get('takings') or 0.0
        return {
            'orders': orders,
            'takings': float_round(takings, precision_digits=2),
            'sessions': row.get('sessions') or 0,
            'customers': row.get('customers') or 0,
            'avg_ticket': float_round(takings / orders, precision_digits=2)
                          if orders else 0.0,
        }

    def _cb_pos_trend(self, opts):
        bucket = self._cb_bucket_expr(opts['granularity'], 'o.date_order')
        where, params = self._cb_pos_domain(opts)
        self.env.cr.execute("""
            SELECT {bucket} AS bucket,
                   SUM(o.amount_total) AS takings,
                   COUNT(*)            AS orders
              FROM pos_order o
             WHERE {where}
             GROUP BY 1
             ORDER BY 1
        """.format(bucket=bucket, where=where), params)
        return self._cb_fill_series(self.env.cr.dictfetchall(), opts,
                                    ['takings', 'orders'])

    def _cb_pos_by_hour(self, opts):
        """Takings by hour of day — the staffing and opening-hours question.

        ``date_order`` is stored in UTC; ``AT TIME ZONE`` shifts it into the
        user's timezone so "the 7pm rush" is really 7pm to the shop.
        """
        tz = self.env.user.tz or 'UTC'
        where, params = self._cb_pos_domain(opts)
        self.env.cr.execute("""
            SELECT EXTRACT(HOUR FROM (o.date_order AT TIME ZONE 'UTC'
                                                   AT TIME ZONE %s))::int AS hour,
                   SUM(o.amount_total) AS takings,
                   COUNT(*)            AS orders
              FROM pos_order o
             WHERE {where}
             GROUP BY 1
        """.format(where=where), [tz] + params)
        by_hour = {r['hour']: r for r in self.env.cr.dictfetchall()}
        return [{
            'hour': hour,
            'label': '%02d:00' % hour,
            'takings': float_round((by_hour.get(hour) or {}).get('takings') or 0.0,
                                   precision_digits=2),
            'orders': (by_hour.get(hour) or {}).get('orders') or 0,
        } for hour in range(24)]

    def _cb_pos_products(self, opts):
        where, params = self._cb_pos_domain(opts)
        self.env.cr.execute("""
            SELECT ol.product_id,
                   SUM(ol.qty)                 AS qty,
                   SUM(ol.price_subtotal_incl) AS takings
              FROM pos_order_line ol
              JOIN pos_order o ON o.id = ol.order_id
             WHERE {where}
             GROUP BY ol.product_id
             ORDER BY 3 DESC
             LIMIT %s
        """.format(where=where), params + [opts['limit']])
        rows = self.env.cr.dictfetchall()
        products = {
            p.id: p for p in self.env['product.product'].browse(
                [r['product_id'] for r in rows]).exists()
        }
        return [{
            'id': r['product_id'],
            'name': products[r['product_id']].display_name,
            'qty': float_round(r['qty'] or 0.0, precision_digits=2),
            'revenue': float_round(r['takings'] or 0.0, precision_digits=2),
        } for r in rows if r['product_id'] in products]

    def _cb_pos_by(self, opts, column, res_model):
        where, params = self._cb_pos_domain(opts)
        self.env.cr.execute("""
            SELECT o.{column}             AS res_id,
                   SUM(o.amount_total)    AS revenue,
                   COUNT(*)               AS invoices
              FROM pos_order o
             WHERE {where}
             GROUP BY 1
             ORDER BY 2 DESC
             LIMIT %s
        """.format(column=column, where=where), params + [opts['limit']])
        return self._cb_label_rows(self.env.cr.dictfetchall(), res_model)

    def _cb_pos_payment_methods(self, opts):
        """Cash vs card vs everything else — reconciliation and float planning."""
        where, params = self._cb_pos_domain(opts)
        self.env.cr.execute("""
            SELECT pm.id            AS res_id,
                   SUM(pay.amount)  AS revenue,
                   COUNT(*)         AS invoices
              FROM pos_payment pay
              JOIN pos_order o ON o.id = pay.pos_order_id
              JOIN pos_payment_method pm ON pm.id = pay.payment_method_id
             WHERE {where}
             GROUP BY pm.id
             ORDER BY 2 DESC
             LIMIT %s
        """.format(where=where), params + [opts['limit']])
        return self._cb_label_rows(self.env.cr.dictfetchall(),
                                   'pos.payment.method')
