# -*- coding: utf-8 -*-
"""Purchasing and Suppliers tab.

Mirror image of the Sales tab: spend is the net of posted **vendor bills**
minus refunds, so it reconciles with the ledger rather than with purchase
orders that may never have been received.
"""

from odoo import _, fields, models
from odoo.tools import float_round


class CbAnalyticsPurchase(models.AbstractModel):
    _inherit = 'cb.analytics'

    def _cb_section_purchasing(self, opts):
        top = self._cb_top_suppliers(opts)
        return {
            'trend': self._cb_spend_trend(opts),
            'top_suppliers': top,
            'concentration': self._cb_supplier_concentration(opts),
            'top_products': self._cb_purchased_products(opts),
            'largest_bills': self._cb_largest_bills(opts),
            'ageing': self._cb_receivable_ageing(opts, 'liability_payable'),
            'orders': self._cb_purchase_order_stats(opts),
        }

    # ------------------------------------------------------------------
    def _cb_spend_trend(self, opts):
        """Spend per bucket, next to revenue so the two can be overlaid.

        Showing spend alone invites the wrong conclusion — a spend spike ahead
        of a sales season is healthy, the same spike in a flat month is not.
        """
        bucket = self._cb_bucket_expr(opts['granularity'],
                                      "COALESCE(m.invoice_date, m.date)")
        where, params = self._cb_invoice_domain_sql(
            opts, ('in_invoice', 'in_refund'))
        self.env.cr.execute("""
            SELECT {bucket}             AS bucket,
                   SUM(l.balance)       AS spend,
                   COUNT(DISTINCT m.id) AS bills
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
             GROUP BY 1
             ORDER BY 1
        """.format(bucket=bucket, where=where), params)
        return self._cb_fill_series(self.env.cr.dictfetchall(), opts,
                                    ['spend', 'bills'])

    def _cb_top_suppliers(self, opts):
        """Spend per supplier, with what is still owed to them."""
        where, params = self._cb_invoice_domain_sql(
            opts, ('in_invoice', 'in_refund'))
        self.env.cr.execute("""
            SELECT m.partner_id                        AS res_id,
                   SUM(l.balance)                      AS spend,
                   COUNT(DISTINCT m.id)                AS bills,
                   MAX(COALESCE(m.invoice_date, m.date)) AS last_bill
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
        # Payables are stored as credits: negate so "we owe 5 000" reads +5 000.
        payable = {
            pid: -amount for pid, amount in self._cb_open_balance_by_partner(
                opts, partner_ids, 'liability_payable').items()
        }
        total = sum(r['spend'] or 0.0 for r in rows) or 0.0
        return [{
            'id': r['res_id'],
            'name': names.get(r['res_id']) or _("(deleted contact)"),
            'spend': float_round(r['spend'] or 0.0, precision_digits=2),
            'bills': r['bills'],
            'avg_bill': float_round((r['spend'] or 0.0) / r['bills'], precision_digits=2)
                        if r['bills'] else 0.0,
            'last_bill': str(r['last_bill']) if r['last_bill'] else None,
            'open_balance': float_round(payable.get(r['res_id'], 0.0), precision_digits=2),
            'share': float_round((r['spend'] or 0.0) / total * 100.0, precision_digits=1)
                     if total else 0.0,
        } for r in rows]

    def _cb_supplier_concentration(self, opts):
        """Single-source risk: how much of spend rides on one vendor.

        Same HHI method as customer concentration, but the interpretation is
        inverted — concentrated *purchasing* is a supply-continuity and
        negotiating-leverage risk, not a revenue risk.
        """
        where, params = self._cb_invoice_domain_sql(
            opts, ('in_invoice', 'in_refund'))
        self.env.cr.execute("""
            SELECT m.partner_id, SUM(l.balance) AS spend
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
               AND m.partner_id IS NOT NULL
             GROUP BY m.partner_id
        """.format(where=where), params)
        spends = sorted((r['spend'] or 0.0
                         for r in self.env.cr.dictfetchall()
                         if (r['spend'] or 0.0) > 0), reverse=True)
        total = sum(spends)
        if not total:
            return {'supplier_count': 0, 'top1': 0.0, 'top5': 0.0,
                    'hhi': 0.0, 'level': 'none'}
        hhi = sum((s / total * 100.0) ** 2 for s in spends)
        return {
            'supplier_count': len(spends),
            'top1': float_round(spends[0] / total * 100.0, precision_digits=1),
            'top5': float_round(sum(spends[:5]) / total * 100.0, precision_digits=1),
            'hhi': float_round(hhi, precision_digits=0),
            'level': 'high' if hhi >= 2500 else ('medium' if hhi >= 1500 else 'low'),
        }

    def _cb_purchased_products(self, opts):
        """What the money is actually being spent on."""
        where, params = self._cb_invoice_domain_sql(
            opts, ('in_invoice', 'in_refund'))
        self.env.cr.execute("""
            SELECT l.product_id,
                   SUM(l.balance) AS spend,
                   SUM(CASE WHEN m.move_type = 'in_refund'
                            THEN -l.quantity ELSE l.quantity END) AS qty,
                   COUNT(DISTINCT m.partner_id) AS suppliers
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
               AND l.product_id IS NOT NULL
             GROUP BY l.product_id
             ORDER BY 2 DESC
             LIMIT %s
        """.format(where=where), params + [opts['limit']])
        rows = self.env.cr.dictfetchall()
        products = {
            p.id: p for p in self.env['product.product'].browse(
                [r['product_id'] for r in rows]).exists()
        }
        out = []
        for row in rows:
            product = products.get(row['product_id'])
            if not product:
                continue
            qty = row['qty'] or 0.0
            spend = row['spend'] or 0.0
            out.append({
                'id': product.id,
                'name': product.display_name,
                'spend': float_round(spend, precision_digits=2),
                'qty': float_round(qty, precision_digits=2),
                'avg_price': float_round(spend / qty, precision_digits=2) if qty else 0.0,
                'suppliers': row['suppliers'],
            })
        return out

    def _cb_largest_bills(self, opts):
        where, params = self._cb_invoice_domain_sql(
            opts, ('in_invoice', 'in_refund'))
        self.env.cr.execute("""
            SELECT m.id, m.name, m.move_type, m.payment_state,
                   COALESCE(m.invoice_date, m.date) AS invoice_date,
                   m.invoice_date_due,
                   -m.amount_total_signed           AS amount,
                   -m.amount_residual_signed        AS residual,
                   p.name                           AS partner_name
              FROM account_move m
         LEFT JOIN res_partner p ON p.id = m.partner_id
             WHERE {where}
             ORDER BY m.amount_total_signed ASC
             LIMIT %s
        """.format(where=where), params + [opts['limit']])
        rows = self.env.cr.dictfetchall()
        for row in rows:
            row['invoice_date'] = row['invoice_date'] and str(row['invoice_date'])
            row['invoice_date_due'] = (row['invoice_date_due']
                                       and str(row['invoice_date_due']))
            row['amount'] = float_round(row['amount'] or 0.0, precision_digits=2)
            row['residual'] = float_round(row['residual'] or 0.0, precision_digits=2)
            row['partner_name'] = row['partner_name'] or _("(no supplier)")
        return rows

    def _cb_purchase_order_stats(self, opts):
        """Operational view of purchasing that bills alone cannot give.

        Late receipts and not-yet-billed orders live on the order, not on the
        bill, and they are exactly the numbers a buyer chases.
        """
        if not self._cb_has_model('purchase.order'):
            return {}
        today = fields.Date.context_today(self)
        self.env.cr.execute("""
            SELECT COUNT(*) FILTER (WHERE po.state IN ('draft', 'sent'))       AS rfq_count,
                   COUNT(*) FILTER (WHERE po.state IN ('purchase', 'done'))    AS confirmed_count,
                   COUNT(*) FILTER (WHERE po.state IN ('purchase', 'done')
                                      AND po.date_planned < %s
                                      AND po.invoice_status != 'invoiced')     AS late_count,
                   COUNT(*) FILTER (WHERE po.state IN ('purchase', 'done')
                                      AND po.invoice_status = 'to invoice')    AS to_bill_count,
                   -- amount_total is in the *order* currency; currency_rate is
                   -- the stored order->company ratio, so dividing brings every
                   -- order onto the same scale before summing.
                   COALESCE(SUM(po.amount_total / NULLIF(po.currency_rate, 0)) FILTER (
                       WHERE po.state IN ('purchase', 'done')), 0.0)           AS confirmed_amount
              FROM purchase_order po
             WHERE po.company_id IN %s
               AND po.date_order::date BETWEEN %s AND %s
        """, [today, tuple(opts['company_ids']), opts['date_from'], opts['date_to']])
        row = self.env.cr.dictfetchone() or {}
        return {
            'rfq_count': row.get('rfq_count') or 0,
            'confirmed_count': row.get('confirmed_count') or 0,
            'late_count': row.get('late_count') or 0,
            'to_bill_count': row.get('to_bill_count') or 0,
            'confirmed_amount': float_round(row.get('confirmed_amount') or 0.0,
                                            precision_digits=2),
        }
