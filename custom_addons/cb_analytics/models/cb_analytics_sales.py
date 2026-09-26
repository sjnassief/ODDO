# -*- coding: utf-8 -*-
"""Sales and Products tabs.

Both read from posted customer invoices so that every figure ties back to the
ledger. See ``cb_analytics.py`` for the shared conventions.
"""

from odoo import _, api, models
from odoo.tools import float_round


class CbAnalyticsSales(models.AbstractModel):
    _inherit = 'cb.analytics'

    # ==================================================================
    # Sales tab
    # ==================================================================
    def _cb_section_sales(self, opts):
        return {
            'trend': self._cb_sales_trend(opts),
            'largest_invoices': self._cb_largest_invoices(opts),
            'by_salesperson': self._cb_sales_by(opts, 'invoice_user_id', 'res.users'),
            'by_team': self._cb_sales_by_team(opts),
            'by_category': self._cb_sales_by_category(opts),
            'by_weekday': self._cb_sales_by_weekday(opts),
            'by_journal': self._cb_sales_by_journal(opts),
        }

    def _cb_sales_trend(self, opts):
        """Revenue and invoice count per bucket, current vs previous period.

        The previous series is returned aligned by *index* rather than by date
        so the chart can overlay two windows of equal length.
        """
        bucket = self._cb_bucket_expr(opts['granularity'],
                                      "COALESCE(m.invoice_date, m.date)")
        where, params = self._cb_invoice_domain_sql(
            opts, ('out_invoice', 'out_refund'))
        self.env.cr.execute("""
            SELECT {bucket}                       AS bucket,
                   SUM(-l.balance)                AS revenue,
                   COUNT(DISTINCT m.id)           AS invoices
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
             GROUP BY 1
             ORDER BY 1
        """.format(bucket=bucket, where=where), params)
        rows = self.env.cr.dictfetchall()
        current = self._cb_fill_series(rows, opts, ['revenue', 'invoices'])

        previous = []
        if opts['compare']:
            prev_opts = dict(opts, date_from=opts['prev_from'],
                             date_to=opts['prev_to'])
            where_p, params_p = self._cb_invoice_domain_sql(
                opts, ('out_invoice', 'out_refund'), previous=True)
            self.env.cr.execute("""
                SELECT {bucket}        AS bucket,
                       SUM(-l.balance) AS revenue
                  FROM account_move_line l
                  JOIN account_move m ON m.id = l.move_id
                 WHERE {where}
                   AND l.display_type = 'product'
                 GROUP BY 1
                 ORDER BY 1
            """.format(bucket=bucket, where=where_p), params_p)
            previous = self._cb_fill_series(
                self.env.cr.dictfetchall(), prev_opts, ['revenue'])

        return {'current': current, 'previous': previous}

    def _cb_largest_invoices(self, opts):
        """Biggest posted invoices in the window.

        ``amount_total_signed`` is the company-currency total and is already
        negative for credit notes, so ordering by it puts the largest sale at
        the top and the largest refund at the bottom without extra maths.
        """
        where, params = self._cb_invoice_domain_sql(
            opts, ('out_invoice', 'out_refund'))
        self.env.cr.execute("""
            SELECT m.id,
                   m.name,
                   m.move_type,
                   m.payment_state,
                   COALESCE(m.invoice_date, m.date)  AS invoice_date,
                   m.invoice_date_due,
                   m.amount_total_signed             AS amount,
                   m.amount_residual_signed          AS residual,
                   p.id                              AS partner_id,
                   p.name                            AS partner_name
              FROM account_move m
         LEFT JOIN res_partner p ON p.id = m.partner_id
             WHERE {where}
             ORDER BY m.amount_total_signed DESC
             LIMIT %s
        """.format(where=where), params + [opts['limit']])
        rows = self.env.cr.dictfetchall()
        for row in rows:
            row['invoice_date'] = row['invoice_date'] and str(row['invoice_date'])
            row['invoice_date_due'] = (row['invoice_date_due']
                                       and str(row['invoice_date_due']))
            row['amount'] = float_round(row['amount'] or 0.0, precision_digits=2)
            row['residual'] = float_round(row['residual'] or 0.0, precision_digits=2)
            row['partner_name'] = row['partner_name'] or _("(no customer)")
        return rows

    def _cb_sales_by(self, opts, column, res_model):
        """Revenue grouped by a many2one column on ``account_move``."""
        where, params = self._cb_invoice_domain_sql(
            opts, ('out_invoice', 'out_refund'))
        self.env.cr.execute("""
            SELECT m.{column}           AS res_id,
                   SUM(-l.balance)      AS revenue,
                   COUNT(DISTINCT m.id) AS invoices
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
             GROUP BY 1
             ORDER BY 2 DESC
             LIMIT %s
        """.format(column=column, where=where), params + [opts['limit']])
        return self._cb_label_rows(self.env.cr.dictfetchall(), res_model)

    def _cb_sales_by_team(self, opts):
        if not self._cb_has_model('crm.team'):
            return []
        return self._cb_sales_by(opts, 'team_id', 'crm.team')

    def _cb_sales_by_journal(self, opts):
        return self._cb_sales_by(opts, 'journal_id', 'account.journal')

    def _cb_sales_by_category(self, opts):
        """Revenue by product category — the fastest read on product mix."""
        where, params = self._cb_invoice_domain_sql(
            opts, ('out_invoice', 'out_refund'))
        self.env.cr.execute("""
            SELECT c.id             AS res_id,
                   SUM(-l.balance)  AS revenue,
                   SUM(CASE WHEN m.move_type = 'out_refund'
                            THEN -l.quantity ELSE l.quantity END) AS qty
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN product_product pp ON pp.id = l.product_id
              JOIN product_template pt ON pt.id = pp.product_tmpl_id
              JOIN product_category c ON c.id = pt.categ_id
             WHERE {where}
               AND l.display_type = 'product'
             GROUP BY c.id
             ORDER BY 2 DESC
             LIMIT %s
        """.format(where=where), params + [opts['limit']])
        return self._cb_label_rows(self.env.cr.dictfetchall(), 'product.category')

    def _cb_sales_by_weekday(self, opts):
        """Revenue by day of week — drives staffing and promotion timing.

        Postgres ``dow`` is 0=Sunday. Re-indexed to Monday-first, which matches
        how the business reads a week.
        """
        where, params = self._cb_invoice_domain_sql(
            opts, ('out_invoice', 'out_refund'))
        self.env.cr.execute("""
            SELECT EXTRACT(DOW FROM COALESCE(m.invoice_date, m.date))::int AS dow,
                   SUM(-l.balance)      AS revenue,
                   COUNT(DISTINCT m.id) AS invoices
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
             GROUP BY 1
        """.format(where=where), params)
        by_dow = {r['dow']: r for r in self.env.cr.dictfetchall()}
        names = [_("Monday"), _("Tuesday"), _("Wednesday"), _("Thursday"),
                 _("Friday"), _("Saturday"), _("Sunday")]
        out = []
        for index, name in enumerate(names):
            pg_dow = (index + 1) % 7  # Monday(0) -> 1 ... Sunday(6) -> 0
            row = by_dow.get(pg_dow) or {}
            out.append({
                'name': name,
                'revenue': float_round(row.get('revenue') or 0.0, precision_digits=2),
                'invoices': row.get('invoices') or 0,
            })
        return out

    # ==================================================================
    # Products tab
    # ==================================================================
    def _cb_section_products(self, opts):
        rows = self._cb_product_rows(opts)
        return {
            # Best by money and best by units are answers to different
            # questions — one drives revenue, the other drives stock and
            # fulfilment load — so both lists are returned.
            'top_by_revenue': rows[:opts['limit']],
            'top_by_quantity': sorted(
                rows, key=lambda r: r['qty'], reverse=True)[:opts['limit']],
            'top_by_margin': sorted(
                (r for r in rows if r['has_cost']),
                key=lambda r: r['margin'], reverse=True)[:opts['limit']],
            'worst_by_margin': sorted(
                (r for r in rows if r['has_cost']),
                key=lambda r: r['margin'])[:opts['limit']],
            'category_mix': self._cb_sales_by_category(opts),
            'product_count': len(rows),
        }

    def _cb_product_rows(self, opts):
        """Per-product revenue, units, cost and margin for the window.

        Returns *every* product sold (not just the top N) because the Products
        tab slices the same list four different ways; slicing in Python beats
        four round-trips.
        """
        where, params = self._cb_invoice_domain_sql(
            opts, ('out_invoice', 'out_refund'))
        self.env.cr.execute("""
            SELECT l.product_id,
                   SUM(-l.balance)      AS revenue,
                   SUM(CASE WHEN m.move_type = 'out_refund'
                            THEN -l.quantity ELSE l.quantity END) AS qty,
                   COUNT(DISTINCT m.id)         AS invoices,
                   COUNT(DISTINCT m.partner_id) AS customers
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
               AND l.product_id IS NOT NULL
             GROUP BY l.product_id
             ORDER BY 2 DESC
        """.format(where=where), params)
        rows = self.env.cr.dictfetchall()
        if not rows:
            return []

        products = self.env['product.product'].browse(
            [r['product_id'] for r in rows]
        ).with_company(self.env.company).exists()
        info = {
            p.id: {
                'name': p.display_name,
                'default_code': p.default_code or '',
                'categ': p.categ_id.display_name or '',
                'uom': p.uom_id.name or '',
                'cost': p.standard_price or 0.0,
            }
            for p in products
        }

        total_revenue = sum(r['revenue'] or 0.0 for r in rows) or 0.0
        out = []
        for row in rows:
            meta = info.get(row['product_id'])
            if not meta:
                continue  # product deleted since the invoice was posted
            revenue = row['revenue'] or 0.0
            qty = row['qty'] or 0.0
            cost_total = meta['cost'] * qty
            margin = revenue - cost_total
            out.append({
                'id': row['product_id'],
                'name': meta['name'],
                'default_code': meta['default_code'],
                'category': meta['categ'],
                'uom': meta['uom'],
                'revenue': float_round(revenue, precision_digits=2),
                'qty': float_round(qty, precision_digits=2),
                'invoices': row['invoices'],
                'customers': row['customers'],
                'avg_price': float_round(revenue / qty, precision_digits=2) if qty else 0.0,
                'cost': float_round(cost_total, precision_digits=2),
                'margin': float_round(margin, precision_digits=2),
                'margin_pct': float_round(margin / revenue * 100.0, precision_digits=1)
                              if revenue else 0.0,
                'has_cost': bool(meta['cost']),
                'share': float_round(revenue / total_revenue * 100.0, precision_digits=1)
                         if total_revenue else 0.0,
            })
        return out

    # ==================================================================
    # Shared
    # ==================================================================
    @api.model
    def _cb_label_rows(self, rows, res_model):
        """Attach display names to ``GROUP BY``-on-foreign-key output.

        Resolved through the ORM in one ``browse`` so translated names and
        ``_compute_display_name`` overrides are honoured — a raw join on
        ``name`` would return the wrong language and break on jsonb name
        columns.
        """
        ids = [r['res_id'] for r in rows if r.get('res_id')]
        names = {}
        if ids:
            records = self.env[res_model].browse(ids).exists()
            names = {rec.id: rec.display_name for rec in records}
        out = []
        for row in rows:
            res_id = row.get('res_id')
            out.append({
                'id': res_id,
                'name': names.get(res_id) or _("Unassigned"),
                'revenue': float_round(row.get('revenue') or 0.0, precision_digits=2),
                'qty': float_round(row.get('qty') or 0.0, precision_digits=2),
                'invoices': row.get('invoices') or 0,
            })
        return out
