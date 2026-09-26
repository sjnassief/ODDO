# -*- coding: utf-8 -*-
"""Customers tab.

Beyond "who bought most", this answers the questions that actually change
behaviour: how concentrated is the revenue, who pays late, and who stopped
buying.
"""

from datetime import timedelta

from odoo import _, fields, models
from odoo.tools import float_round

from .cb_analytics import DORMANT_DAYS

#: Ageing buckets, in days overdue. ``None`` upper bound = "and older".
AGEING_BUCKETS = [
    (None, 0, 'not_due'),
    (0, 30, 'b_0_30'),
    (30, 60, 'b_30_60'),
    (60, 90, 'b_60_90'),
    (90, None, 'b_90_plus'),
]


class CbAnalyticsCustomers(models.AbstractModel):
    _inherit = 'cb.analytics'

    def _cb_section_customers(self, opts):
        top = self._cb_top_customers(opts)
        return {
            'top_customers': top,
            'concentration': self._cb_concentration(top, opts),
            'new_vs_returning': self._cb_new_vs_returning(opts),
            'ageing': self._cb_receivable_ageing(opts, 'asset_receivable'),
            'slowest_payers': self._cb_slowest_payers(opts),
            'dormant': self._cb_dormant_customers(opts),
            'acquisition': self._cb_acquisition_trend(opts),
        }

    # ------------------------------------------------------------------
    def _cb_top_customers(self, opts):
        """Revenue per customer, with recency and payment behaviour.

        ``days_to_pay`` is measured from invoice date to the *reconciliation*
        date of the receivable line, which is when the money actually landed —
        not ``payment_state``, which only says whether it landed at all.
        """
        where, params = self._cb_invoice_domain_sql(
            opts, ('out_invoice', 'out_refund'))
        self.env.cr.execute("""
            SELECT m.partner_id                        AS res_id,
                   SUM(-l.balance)                     AS revenue,
                   COUNT(DISTINCT m.id)                AS invoices,
                   MAX(COALESCE(m.invoice_date, m.date)) AS last_invoice,
                   MIN(COALESCE(m.invoice_date, m.date)) AS first_invoice
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
               AND m.partner_id IS NOT NULL
             GROUP BY m.partner_id
             ORDER BY 2 DESC
             LIMIT %s
        """.format(where=where), params + [opts['limit']])
        rows = self.env.cr.dictfetchall()
        if not rows:
            return []

        partner_ids = [r['res_id'] for r in rows]
        names = {
            p.id: p.display_name
            for p in self.env['res.partner'].browse(partner_ids).exists()
        }
        open_by_partner = self._cb_open_balance_by_partner(
            opts, partner_ids, 'asset_receivable')
        dtp = self._cb_days_to_pay(opts, partner_ids, ('out_invoice',))

        total = sum(r['revenue'] or 0.0 for r in rows) or 0.0
        out = []
        for row in rows:
            revenue = row['revenue'] or 0.0
            pid = row['res_id']
            out.append({
                'id': pid,
                'name': names.get(pid) or _("(deleted contact)"),
                'revenue': float_round(revenue, precision_digits=2),
                'invoices': row['invoices'],
                'avg_invoice': float_round(revenue / row['invoices'], precision_digits=2)
                               if row['invoices'] else 0.0,
                'last_invoice': str(row['last_invoice']) if row['last_invoice'] else None,
                'first_invoice': str(row['first_invoice']) if row['first_invoice'] else None,
                'open_balance': float_round(open_by_partner.get(pid, 0.0), precision_digits=2),
                'days_to_pay': dtp.get(pid),
                'share': float_round(revenue / total * 100.0, precision_digits=1)
                         if total else 0.0,
            })
        return out

    def _cb_concentration(self, top_rows, opts):
        """How dependent the business is on a handful of customers.

        Reported two ways because they fail differently:

        * **Top-N share** is intuitive but hides the shape of the tail.
        * **HHI** (sum of squared revenue shares, 0-10 000) captures the whole
          distribution. Competition regulators treat >2 500 as concentrated;
          the same threshold is a fair warning line for customer risk.
        """
        where, params = self._cb_invoice_domain_sql(
            opts, ('out_invoice', 'out_refund'))
        self.env.cr.execute("""
            SELECT m.partner_id, SUM(-l.balance) AS revenue
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
               AND m.partner_id IS NOT NULL
             GROUP BY m.partner_id
        """.format(where=where), params)
        revenues = [r['revenue'] or 0.0 for r in self.env.cr.dictfetchall()]
        # Negative totals (a customer net-refunded in the window) would make
        # shares meaningless, so they are excluded from the risk measure.
        revenues = sorted((r for r in revenues if r > 0), reverse=True)
        total = sum(revenues)
        if not total:
            return {'customer_count': 0, 'top1': 0.0, 'top5': 0.0,
                    'top10': 0.0, 'hhi': 0.0, 'level': 'none'}

        def share(n):
            return float_round(sum(revenues[:n]) / total * 100.0, precision_digits=1)

        hhi = sum((r / total * 100.0) ** 2 for r in revenues)
        if hhi >= 2500:
            level = 'high'
        elif hhi >= 1500:
            level = 'medium'
        else:
            level = 'low'
        return {
            'customer_count': len(revenues),
            'top1': share(1),
            'top5': share(5),
            'top10': share(10),
            'hhi': float_round(hhi, precision_digits=0),
            'level': level,
        }

    def _cb_new_vs_returning(self, opts):
        """Split the window's revenue between first-time and repeat customers.

        "New" means the customer had **no posted invoice ever** before the
        window opened — not merely none in the previous window, which would
        recount lapsed customers as acquisitions every period.
        """
        where, params = self._cb_invoice_domain_sql(
            opts, ('out_invoice', 'out_refund'))
        self.env.cr.execute("""
            WITH period AS (
                SELECT m.partner_id, SUM(-l.balance) AS revenue,
                       COUNT(DISTINCT m.id) AS invoices
                  FROM account_move_line l
                  JOIN account_move m ON m.id = l.move_id
                 WHERE {where}
                   AND l.display_type = 'product'
                   AND m.partner_id IS NOT NULL
                 GROUP BY m.partner_id
            ), history AS (
                SELECT DISTINCT m.partner_id
                  FROM account_move m
                 WHERE m.state = 'posted'
                   AND m.move_type IN ('out_invoice', 'out_refund')
                   AND m.company_id IN %s
                   AND COALESCE(m.invoice_date, m.date) < %s
            )
            SELECT (h.partner_id IS NOT NULL) AS returning,
                   COUNT(*)                   AS customers,
                   SUM(p.revenue)             AS revenue,
                   SUM(p.invoices)            AS invoices
              FROM period p
         LEFT JOIN history h ON h.partner_id = p.partner_id
             GROUP BY 1
        """.format(where=where),
            params + [tuple(opts['company_ids']), opts['date_from']])

        result = {
            'new': {'customers': 0, 'revenue': 0.0, 'invoices': 0},
            'returning': {'customers': 0, 'revenue': 0.0, 'invoices': 0},
        }
        for row in self.env.cr.dictfetchall():
            key = 'returning' if row['returning'] else 'new'
            result[key] = {
                'customers': row['customers'] or 0,
                'revenue': float_round(row['revenue'] or 0.0, precision_digits=2),
                'invoices': int(row['invoices'] or 0),
            }
        total_rev = result['new']['revenue'] + result['returning']['revenue']
        result['new_revenue_share'] = (
            float_round(result['new']['revenue'] / total_rev * 100.0, precision_digits=1)
            if total_rev else 0.0)
        return result

    def _cb_acquisition_trend(self, opts):
        """New customers won per bucket — the leading indicator for revenue."""
        bucket = self._cb_bucket_expr(opts['granularity'], 'first_seen')
        self.env.cr.execute("""
            WITH firsts AS (
                SELECT m.partner_id,
                       MIN(COALESCE(m.invoice_date, m.date)) AS first_seen
                  FROM account_move m
                 WHERE m.state = 'posted'
                   AND m.move_type = 'out_invoice'
                   AND m.company_id IN %s
                   AND m.partner_id IS NOT NULL
                 GROUP BY m.partner_id
            )
            SELECT {bucket} AS bucket, COUNT(*) AS customers
              FROM firsts
             WHERE first_seen BETWEEN %s AND %s
             GROUP BY 1
             ORDER BY 1
        """.format(bucket=bucket),
            [tuple(opts['company_ids']), opts['date_from'], opts['date_to']])
        return self._cb_fill_series(self.env.cr.dictfetchall(), opts, ['customers'])

    # ------------------------------------------------------------------
    # Receivables
    # ------------------------------------------------------------------
    def _cb_receivable_ageing(self, opts, account_type):
        """Ageing of the open balance **as of today**.

        Snapshot, not period-filtered: what is owed is owed regardless of when
        it was invoiced. See ``_cb_receivable_totals`` for the same reasoning.
        """
        today = fields.Date.context_today(self)
        self.env.cr.execute("""
            SELECT (%s - COALESCE(l.date_maturity, m.invoice_date, m.date))::int AS days,
                   SUM(l.amount_residual) AS amount
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN account_account a ON a.id = l.account_id
             WHERE m.state = 'posted'
               AND m.company_id IN %s
               AND a.account_type = %s
               AND l.reconciled IS NOT TRUE
             GROUP BY 1
        """, [today, tuple(opts['company_ids']), account_type])

        labels = {
            'not_due': _("Not due"),
            'b_0_30': _("1 – 30 days"),
            'b_30_60': _("31 – 60 days"),
            'b_60_90': _("61 – 90 days"),
            'b_90_plus': _("90+ days"),
        }
        totals = {key: 0.0 for _lo, _hi, key in AGEING_BUCKETS}
        for row in self.env.cr.dictfetchall():
            days = row['days'] or 0
            amount = row['amount'] or 0.0
            for low, high, key in AGEING_BUCKETS:
                if (low is None or days > low) and (high is None or days <= high):
                    totals[key] += amount
                    break

        grand = sum(totals.values())
        return {
            'buckets': [
                {
                    'key': key,
                    'label': labels[key],
                    'amount': float_round(totals[key], precision_digits=2),
                    'share': float_round(totals[key] / grand * 100.0, precision_digits=1)
                             if grand else 0.0,
                    'overdue': key != 'not_due',
                }
                for _lo, _hi, key in AGEING_BUCKETS
            ],
            'total': float_round(grand, precision_digits=2),
            'overdue': float_round(grand - totals['not_due'], precision_digits=2),
        }

    def _cb_open_balance_by_partner(self, opts, partner_ids, account_type):
        """Open (unreconciled) balance per partner, as of today."""
        if not partner_ids:
            return {}
        self.env.cr.execute("""
            SELECT l.partner_id, SUM(l.amount_residual) AS amount
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN account_account a ON a.id = l.account_id
             WHERE m.state = 'posted'
               AND m.company_id IN %s
               AND a.account_type = %s
               AND l.reconciled IS NOT TRUE
               AND l.partner_id IN %s
             GROUP BY l.partner_id
        """, [tuple(opts['company_ids']), account_type, tuple(partner_ids)])
        return {r['partner_id']: r['amount'] or 0.0
                for r in self.env.cr.dictfetchall()}

    def _cb_days_to_pay(self, opts, partner_ids, move_types):
        """Average days from invoice date to full reconciliation, per partner.

        Uses ``full_reconcile_id`` so only genuinely settled invoices count; a
        part-paid invoice has no payment date yet and averaging it in would
        flatter the figure.
        """
        if not partner_ids:
            return {}
        self.env.cr.execute("""
            SELECT l.partner_id,
                   AVG(GREATEST((fr.paid_on - COALESCE(m.invoice_date, m.date))::int, 0))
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
               AND m.move_type IN %s
               AND m.company_id IN %s
               AND a.account_type IN ('asset_receivable', 'liability_payable')
               AND l.partner_id IN %s
               AND l.full_reconcile_id IS NOT NULL
               AND COALESCE(m.invoice_date, m.date) >= %s
             GROUP BY l.partner_id
        """, [tuple(move_types), tuple(opts['company_ids']), tuple(partner_ids),
              opts['date_from'] - timedelta(days=365)])
        return {r['partner_id']: float_round(r['days'] or 0.0, precision_digits=1)
                for r in self.env.cr.dictfetchall()}

    def _cb_slowest_payers(self, opts):
        """Customers with the largest overdue balance, worst first.

        Ranked by money at risk rather than days late: a 200-day-old invoice
        for a trivial amount is a bookkeeping chore, not a cash problem.
        """
        today = fields.Date.context_today(self)
        self.env.cr.execute("""
            SELECT l.partner_id                    AS res_id,
                   SUM(l.amount_residual)          AS overdue,
                   MAX((%s - COALESCE(l.date_maturity, m.invoice_date, m.date))::int)
                       AS max_days,
                   COUNT(DISTINCT m.id)            AS invoices
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN account_account a ON a.id = l.account_id
             WHERE m.state = 'posted'
               AND m.company_id IN %s
               AND a.account_type = 'asset_receivable'
               AND l.reconciled IS NOT TRUE
               AND l.partner_id IS NOT NULL
               AND COALESCE(l.date_maturity, m.invoice_date, m.date) < %s
             GROUP BY l.partner_id
            HAVING SUM(l.amount_residual) > 0
             ORDER BY 2 DESC
             LIMIT %s
        """, [today, tuple(opts['company_ids']), today, opts['limit']])
        rows = self.env.cr.dictfetchall()
        names = {
            p.id: p.display_name
            for p in self.env['res.partner'].browse(
                [r['res_id'] for r in rows]).exists()
        }
        return [{
            'id': r['res_id'],
            'name': names.get(r['res_id']) or _("(deleted contact)"),
            'overdue': float_round(r['overdue'] or 0.0, precision_digits=2),
            'max_days': r['max_days'] or 0,
            'invoices': r['invoices'],
        } for r in rows]

    def _cb_dormant_customers(self, opts):
        """Customers who used to buy and have gone quiet.

        The churn signal for a business with no subscriptions: rank by
        historical value so the list is a call sheet, not an audit.
        """
        today = fields.Date.context_today(self)
        cutoff = today - timedelta(days=DORMANT_DAYS)
        self.env.cr.execute("""
            SELECT m.partner_id                          AS res_id,
                   MAX(COALESCE(m.invoice_date, m.date)) AS last_invoice,
                   SUM(-l.balance)                       AS lifetime_revenue,
                   COUNT(DISTINCT m.id)                  AS invoices
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE m.state = 'posted'
               AND m.move_type IN ('out_invoice', 'out_refund')
               AND m.company_id IN %s
               AND l.display_type = 'product'
               AND m.partner_id IS NOT NULL
             GROUP BY m.partner_id
            HAVING MAX(COALESCE(m.invoice_date, m.date)) < %s
               AND SUM(-l.balance) > 0
             ORDER BY 3 DESC
             LIMIT %s
        """, [tuple(opts['company_ids']), cutoff, opts['limit']])
        rows = self.env.cr.dictfetchall()
        names = {
            p.id: p.display_name
            for p in self.env['res.partner'].browse(
                [r['res_id'] for r in rows]).exists()
        }
        return [{
            'id': r['res_id'],
            'name': names.get(r['res_id']) or _("(deleted contact)"),
            'last_invoice': str(r['last_invoice']),
            'days_since': (today - r['last_invoice']).days,
            'lifetime_revenue': float_round(r['lifetime_revenue'] or 0.0,
                                            precision_digits=2),
            'invoices': r['invoices'],
        } for r in rows]
