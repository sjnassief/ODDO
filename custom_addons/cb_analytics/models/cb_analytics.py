# -*- coding: utf-8 -*-
"""CareerBook Business Analytics — core engine.

Everything the dashboard renders comes through :meth:`CbAnalytics.get_dashboard_data`.

Three design rules hold across every section file:

1. **Aggregate in PostgreSQL, never in Python.** A "top customers" list on a
   database with two million journal items must not instantiate two million
   records. Every section issues a small number of ``GROUP BY`` queries and
   returns primitives.

2. **Company currency only.** ``account_move_line.balance`` and
   ``amount_residual`` are stored in the *company* currency, so summing them
   across a multi-currency database is meaningful. The per-document
   ``amount_total`` columns are not, and are avoided for money maths.

3. **Posted invoices define revenue.** Revenue is the net of posted customer
   invoices minus posted credit notes. That reconciles with the ledger, which
   is what makes the dashboard usable for decisions rather than indicative.

Security note
-------------
Raw SQL bypasses ``ir.rule``. Access is therefore gated at the action/group
level (see ``security/``), and every query is still constrained to the
companies in the user's *allowed* company set.
"""

import logging
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import float_round

_logger = logging.getLogger(__name__)

#: Tabs the client may ask for. Anything else is rejected rather than silently
#: returning an empty payload, so a typo in the JS surfaces immediately.
SECTIONS = (
    'overview', 'sales', 'products', 'customers',
    'purchasing', 'inventory', 'finance', 'pos',
)

#: How many rows a "top N" list returns unless the client overrides it.
DEFAULT_LIMIT = 10
MAX_LIMIT = 100

#: A customer with no invoice for this many days is reported as "dormant".
DORMANT_DAYS = 90

#: Stock with no outgoing move for this many days is reported as "dead".
DEAD_STOCK_DAYS = 180


class CbAnalytics(models.AbstractModel):
    """Read-only analytical façade over the operational models.

    Abstract on purpose: the dashboard stores nothing. Every figure is derived
    live from the source documents, so there is no aggregate table to fall out
    of sync with the ledger and no migration to run when history is corrected.
    """

    _name = 'cb.analytics'
    _description = 'CareerBook Business Analytics'

    # ==================================================================
    # Entry point
    # ==================================================================
    @api.model
    def get_dashboard_data(self, options=None):
        """Return the payload for one dashboard tab.

        :param dict options: ``date_from``/``date_to`` (``YYYY-MM-DD``),
            ``preset``, ``section``, ``limit``, ``compare`` (bool).
        :rtype: dict
        :return: ``{'meta': {...}, 'kpis': [...], 'section': str, 'data': {...}}``

        One tab per round-trip, rather than the whole dashboard at once: the
        Overview tab must paint fast, and most users never open Inventory.
        """
        self._cb_check_access()
        opts = self._cb_normalise_options(options)
        section = opts['section']

        payload = {
            'meta': self._cb_meta(opts),
            'section': section,
            'options': {
                'date_from': fields.Date.to_string(opts['date_from']),
                'date_to': fields.Date.to_string(opts['date_to']),
                'preset': opts['preset'],
                'limit': opts['limit'],
                'compare': opts['compare'],
            },
        }

        # KPI strip is shared chrome — it is shown above every tab.
        payload['kpis'] = self._cb_kpis(opts)

        builder = getattr(self, '_cb_section_%s' % section, None)
        if builder is None:
            # Unreachable via the UI; a guard for API callers.
            payload['data'] = {}
            _logger.warning("cb_analytics: no builder for section %r", section)
        else:
            payload['data'] = builder(opts)

        return payload

    # ==================================================================
    # Access control
    # ==================================================================
    def _cb_check_access(self):
        """Refuse callers outside the analytics groups.

        The client action is already group-restricted, but ``get_dashboard_data``
        is a public RPC endpoint: without this an ordinary employee could read
        company-wide revenue straight off the bus.
        """
        if self.env.su or self.env.user._is_admin():
            return
        if not self.env.user.has_group('cb_analytics.group_cb_analytics_user'):
            raise AccessError(_(
                "You do not have access to Business Analytics. "
                "Ask an administrator for the 'Business Analytics' access right."
            ))

    # ==================================================================
    # Options / period maths
    # ==================================================================
    @api.model
    def _cb_normalise_options(self, options):
        """Validate and complete the client's options dict.

        Never trusts the client: dates are parsed, the limit is clamped, and
        the section is whitelisted, because all three reach SQL.
        """
        options = dict(options or {})
        today = fields.Date.context_today(self)

        preset = options.get('preset') or 'this_month'
        if preset == 'custom':
            date_from = self._cb_to_date(options.get('date_from'))
            date_to = self._cb_to_date(options.get('date_to'))
            if not date_from or not date_to:
                preset, date_from, date_to = 'this_month', None, None
        else:
            date_from = date_to = None

        if date_from is None:
            date_from, date_to = self._cb_preset_range(preset, today)
        if date_from > date_to:
            date_from, date_to = date_to, date_from

        section = options.get('section') or 'overview'
        if section not in SECTIONS:
            section = 'overview'

        try:
            limit = int(options.get('limit') or DEFAULT_LIMIT)
        except (TypeError, ValueError):
            limit = DEFAULT_LIMIT
        limit = max(3, min(limit, MAX_LIMIT))

        # Comparison window: the immediately preceding window of equal length,
        # which is the only comparison that is honest for arbitrary custom
        # ranges. (Year-on-year is offered separately by the 'last_year' preset.)
        span = (date_to - date_from).days + 1
        prev_to = date_from - timedelta(days=1)
        prev_from = prev_to - timedelta(days=span - 1)

        return {
            'preset': preset,
            'date_from': date_from,
            'date_to': date_to,
            'prev_from': prev_from,
            'prev_to': prev_to,
            'section': section,
            'limit': limit,
            'compare': bool(options.get('compare', True)),
            'company_ids': self.env.companies.ids or [self.env.company.id],
            'granularity': self._cb_granularity(date_from, date_to),
        }

    @api.model
    def _cb_to_date(self, value):
        if not value:
            return None
        try:
            return fields.Date.to_date(value)
        except (ValueError, TypeError):
            return None

    @api.model
    def _cb_preset_range(self, preset, today):
        """Map a named preset onto a concrete closed date interval."""
        if preset == 'today':
            return today, today
        if preset == 'yesterday':
            d = today - timedelta(days=1)
            return d, d
        if preset == 'last_7':
            return today - timedelta(days=6), today
        if preset == 'last_30':
            return today - timedelta(days=29), today
        if preset == 'last_90':
            return today - timedelta(days=89), today
        if preset == 'this_month':
            return today.replace(day=1), today
        if preset == 'last_month':
            first = today.replace(day=1) - relativedelta(months=1)
            return first, first + relativedelta(months=1) - timedelta(days=1)
        if preset == 'this_quarter':
            q_first_month = 3 * ((today.month - 1) // 3) + 1
            return today.replace(month=q_first_month, day=1), today
        if preset == 'this_year':
            return today.replace(month=1, day=1), today
        if preset == 'last_year':
            first = today.replace(month=1, day=1) - relativedelta(years=1)
            return first, first.replace(month=12, day=31)
        # Unknown preset -> month to date.
        return today.replace(day=1), today

    @api.model
    def _cb_granularity(self, date_from, date_to):
        """Pick a trend bucket that yields a readable number of points.

        Roughly 7-60 points: below that a chart says nothing, above it the
        labels collide.
        """
        span = (date_to - date_from).days + 1
        if span <= 62:
            return 'day'
        if span <= 400:
            return 'week'
        return 'month'

    # ==================================================================
    # SQL helpers
    # ==================================================================
    @api.model
    def _cb_invoice_domain_sql(self, opts, move_types, prefix='m', previous=False):
        """SQL fragment + params selecting posted invoices in the window.

        Shared by every section so that "revenue" means exactly the same thing
        on the Overview tab as on the Customers tab.

        ``COALESCE(invoice_date, date)`` because a posted invoice always has an
        invoice date, but miscellaneous or imported documents may not, and
        dropping them silently would make totals disagree with the ledger.
        """
        date_from = opts['prev_from'] if previous else opts['date_from']
        date_to = opts['prev_to'] if previous else opts['date_to']
        where = """
            {p}.state = 'posted'
            AND {p}.move_type IN %s
            AND {p}.company_id IN %s
            AND COALESCE({p}.invoice_date, {p}.date) BETWEEN %s AND %s
        """.format(p=prefix)
        params = [tuple(move_types), tuple(opts['company_ids']), date_from, date_to]
        return where, params

    @api.model
    def _cb_bucket_expr(self, granularity, column):
        """``date_trunc`` expression for the trend bucket.

        The granularity is chosen server-side from a closed set, never taken
        from the client, so interpolating it into SQL is safe.
        """
        unit = {'day': 'day', 'week': 'week', 'month': 'month'}[granularity]
        return "date_trunc('%s', %s)::date" % (unit, column)

    @api.model
    def _cb_fill_series(self, rows, opts, value_keys):
        """Turn sparse ``GROUP BY`` output into a dense, ordered series.

        Postgres returns no row for a day with no invoices. Plotting that
        directly makes a quiet week look like a short month, so gaps are
        filled with explicit zeros.
        """
        granularity = opts['granularity']
        by_bucket = {r['bucket']: r for r in rows}

        buckets = []
        cursor = self._cb_truncate(opts['date_from'], granularity)
        end = opts['date_to']
        step = {
            'day': relativedelta(days=1),
            'week': relativedelta(weeks=1),
            'month': relativedelta(months=1),
        }[granularity]
        # Hard stop: a corrupt range must not spin forever.
        for _i in range(2000):
            if cursor > end:
                break
            buckets.append(cursor)
            cursor += step

        series = []
        for bucket in buckets:
            row = by_bucket.get(bucket) or {}
            entry = {'date': fields.Date.to_string(bucket),
                     'label': self._cb_bucket_label(bucket, granularity)}
            for key in value_keys:
                entry[key] = float_round(row.get(key) or 0.0, precision_digits=2)
            series.append(entry)
        return series

    @api.model
    def _cb_truncate(self, day, granularity):
        if granularity == 'month':
            return day.replace(day=1)
        if granularity == 'week':
            # Postgres date_trunc('week') is ISO: Monday-based.
            return day - timedelta(days=day.weekday())
        return day

    @api.model
    def _cb_bucket_label(self, bucket, granularity):
        if granularity == 'month':
            return bucket.strftime('%b %Y')
        if granularity == 'week':
            return _("W%(week)s", week=bucket.strftime('%V %b'))
        return bucket.strftime('%d %b')

    # ==================================================================
    # Presentation helpers
    # ==================================================================
    @api.model
    def _cb_delta(self, current, previous):
        """Percentage change, with the awkward cases spelled out.

        Growth from zero is mathematically infinite; reporting "+∞%" or a
        fabricated "+100%" both mislead, so ``None`` is returned and the client
        renders a dash.
        """
        current = current or 0.0
        previous = previous or 0.0
        if not previous:
            return None
        return float_round((current - previous) / abs(previous) * 100.0,
                           precision_digits=1)

    @api.model
    def _cb_kpi(self, key, label, value, previous=None, unit='currency',
                hint=None, better='up'):
        """Build one KPI card.

        ``better`` tells the client whether a rising number should be green.
        Revenue up is good; days-to-pay up is not.
        """
        return {
            'key': key,
            'label': label,
            'value': float_round(value or 0.0, precision_digits=2),
            'previous': float_round(previous, precision_digits=2)
                        if previous is not None else None,
            'delta': self._cb_delta(value, previous) if previous is not None else None,
            'unit': unit,
            'better': better,
            'hint': hint,
        }

    @api.model
    def _cb_meta(self, opts):
        """Static context the client needs to render and label everything."""
        currency = self.env.company.currency_id
        return {
            'currency_id': currency.id,
            'currency_symbol': currency.symbol,
            'currency_position': currency.position,
            'company_name': self.env.company.name,
            'company_ids': opts['company_ids'],
            'multi_company': len(opts['company_ids']) > 1,
            'granularity': opts['granularity'],
            'today': fields.Date.to_string(fields.Date.context_today(self)),
            'period_label': self._cb_period_label(opts),
            'previous_label': '%s → %s' % (opts['prev_from'], opts['prev_to']),
            'available': self._cb_available_sections(),
            'dormant_days': DORMANT_DAYS,
            'dead_stock_days': DEAD_STOCK_DAYS,
            # The Finance tab is a summary; the full statements live in the
            # Accounting app. Probing the registry keeps cb_analytics
            # installable without it.
            'has_accounting_app': 'cb.account.report' in self.env,
        }

    @api.model
    def _cb_period_label(self, opts):
        if opts['date_from'] == opts['date_to']:
            return opts['date_from'].strftime('%d %b %Y')
        return '%s → %s' % (opts['date_from'].strftime('%d %b %Y'),
                            opts['date_to'].strftime('%d %b %Y'))

    @api.model
    def _cb_available_sections(self):
        """Which tabs to show.

        The module depends only on ``account``; Purchasing, Inventory and POS
        are hidden rather than shown empty when the app is absent. An empty tab
        reads as "the business has no suppliers", which is a different and
        wrong message.
        """
        return {
            'overview': True,
            'sales': True,
            'products': True,
            'customers': True,
            'purchasing': self._cb_has_model('purchase.order'),
            'inventory': self._cb_has_model('stock.quant'),
            'finance': True,
            'pos': self._cb_has_model('pos.order'),
        }

    @api.model
    def _cb_has_model(self, model_name):
        """True when *model_name* is installed and its table really exists.

        Both halves matter: ``model_name in self.env`` can be true mid-upgrade
        before the table is created, and a missing table is a 500, not an empty
        tab.
        """
        if model_name not in self.env:
            return False
        table = self.env[model_name]._table
        self.env.cr.execute("SELECT to_regclass(%s)", [table])
        return bool(self.env.cr.fetchone()[0])

    # ==================================================================
    # Shared KPI strip
    # ==================================================================
    def _cb_kpis(self, opts):
        """Headline numbers shown above every tab.

        Deliberately short. A KPI strip that scrolls is a table.
        """
        cur = self._cb_revenue_totals(opts, previous=False)
        prev = self._cb_revenue_totals(opts, previous=True) if opts['compare'] else {}

        kpis = [
            self._cb_kpi(
                'revenue', _("Revenue"), cur.get('revenue'),
                prev.get('revenue'),
                hint=_("Posted customer invoices minus credit notes."),
            ),
            self._cb_kpi(
                'invoices', _("Invoices"), cur.get('invoice_count'),
                prev.get('invoice_count'), unit='integer',
                hint=_("Number of posted customer invoices."),
            ),
            self._cb_kpi(
                'avg_invoice', _("Average Invoice"), cur.get('avg_invoice'),
                prev.get('avg_invoice'),
                hint=_("Revenue divided by number of invoices."),
            ),
            self._cb_kpi(
                'customers', _("Active Customers"), cur.get('customer_count'),
                prev.get('customer_count'), unit='integer',
                hint=_("Distinct customers invoiced in the period."),
            ),
        ]

        margin = self._cb_margin_totals(opts)
        if margin.get('has_cost'):
            kpis.append(self._cb_kpi(
                'margin', _("Gross Margin"), margin.get('margin_pct'),
                unit='percent',
                hint=_("(Revenue − cost of goods sold) ÷ revenue, valued at "
                       "the product's current cost."),
            ))

        receivable = self._cb_receivable_totals(opts)
        kpis.append(self._cb_kpi(
            'overdue', _("Overdue Receivable"), receivable.get('overdue'),
            unit='currency', better='down',
            hint=_("Unpaid customer balance past its due date, as of today."),
        ))

        if self._cb_has_model('purchase.order'):
            spend = self._cb_spend_totals(opts, previous=False)
            prev_spend = (self._cb_spend_totals(opts, previous=True)
                          if opts['compare'] else {})
            kpis.append(self._cb_kpi(
                'spend', _("Purchase Spend"), spend.get('spend'),
                prev_spend.get('spend'), better='down',
                hint=_("Posted vendor bills minus refunds."),
            ))

        return kpis

    # ------------------------------------------------------------------
    # Totals used by the KPI strip and by several tabs
    # ------------------------------------------------------------------
    def _cb_revenue_totals(self, opts, previous=False):
        """Net revenue, invoice count, distinct customers, average invoice."""
        where, params = self._cb_invoice_domain_sql(
            opts, ('out_invoice', 'out_refund'), previous=previous)
        self.env.cr.execute("""
            SELECT COALESCE(SUM(-l.balance), 0.0)            AS revenue,
                   COUNT(DISTINCT m.id)                      AS invoice_count,
                   COUNT(DISTINCT m.partner_id)              AS customer_count
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
        """.format(where=where), params)
        row = self.env.cr.dictfetchone() or {}
        revenue = row.get('revenue') or 0.0
        count = row.get('invoice_count') or 0
        return {
            'revenue': revenue,
            'invoice_count': count,
            'customer_count': row.get('customer_count') or 0,
            'avg_invoice': (revenue / count) if count else 0.0,
        }

    def _cb_margin_totals(self, opts):
        """Gross margin over the window.

        Cost is the product's *current* ``standard_price``, not the cost at the
        time of sale — Odoo does not store a historical cost on the invoice
        line unless anglo-saxon COGS entries are enabled. This is an
        approximation and is labelled as such in the UI.

        ``standard_price`` is company-dependent (``ir.property``), which SQL
        cannot resolve portably, so costs are read through the ORM for the
        distinct products only — typically hundreds of rows, not millions.
        """
        where, params = self._cb_invoice_domain_sql(
            opts, ('out_invoice', 'out_refund'))
        self.env.cr.execute("""
            SELECT l.product_id,
                   SUM(CASE WHEN m.move_type = 'out_refund'
                            THEN -l.quantity ELSE l.quantity END) AS qty,
                   SUM(-l.balance)                                AS revenue
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
               AND l.product_id IS NOT NULL
             GROUP BY l.product_id
        """.format(where=where), params)
        rows = self.env.cr.dictfetchall()
        if not rows:
            return {'has_cost': False, 'revenue': 0.0, 'cost': 0.0,
                    'margin': 0.0, 'margin_pct': 0.0}

        products = self.env['product.product'].browse(
            [r['product_id'] for r in rows]).with_company(self.env.company)
        costs = {p.id: p.standard_price for p in products.exists()}

        revenue = sum(r['revenue'] or 0.0 for r in rows)
        cost = sum((costs.get(r['product_id']) or 0.0) * (r['qty'] or 0.0)
                   for r in rows)
        margin = revenue - cost
        return {
            'has_cost': any(costs.values()),
            'revenue': revenue,
            'cost': cost,
            'margin': margin,
            'margin_pct': (margin / revenue * 100.0) if revenue else 0.0,
        }

    def _cb_receivable_totals(self, opts):
        """Open and overdue customer balance **as of today**.

        Intentionally not filtered by the selected period: an ageing balance is
        a snapshot of what is owed now, and restricting it to "invoices raised
        last month" would understate exposure.
        """
        today = fields.Date.context_today(self)
        self.env.cr.execute("""
            SELECT COALESCE(SUM(l.amount_residual), 0.0) AS open_amount,
                   COALESCE(SUM(CASE WHEN COALESCE(l.date_maturity, m.invoice_date, m.date) < %s
                                     THEN l.amount_residual ELSE 0.0 END), 0.0) AS overdue
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN account_account a ON a.id = l.account_id
             WHERE m.state = 'posted'
               AND m.company_id IN %s
               AND a.account_type = 'asset_receivable'
               AND l.reconciled IS NOT TRUE
        """, [today, tuple(opts['company_ids'])])
        row = self.env.cr.dictfetchone() or {}
        return {'open': row.get('open_amount') or 0.0,
                'overdue': row.get('overdue') or 0.0}

    def _cb_spend_totals(self, opts, previous=False):
        """Net purchase spend from posted vendor bills."""
        where, params = self._cb_invoice_domain_sql(
            opts, ('in_invoice', 'in_refund'), previous=previous)
        self.env.cr.execute("""
            SELECT COALESCE(SUM(l.balance), 0.0)  AS spend,
                   COUNT(DISTINCT m.id)           AS bill_count,
                   COUNT(DISTINCT m.partner_id)   AS supplier_count
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
               AND l.display_type = 'product'
        """.format(where=where), params)
        row = self.env.cr.dictfetchone() or {}
        return {'spend': row.get('spend') or 0.0,
                'bill_count': row.get('bill_count') or 0,
                'supplier_count': row.get('supplier_count') or 0}
