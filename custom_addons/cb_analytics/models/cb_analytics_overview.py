# -*- coding: utf-8 -*-
"""Overview tab and the automated insight engine.

A dashboard that only draws charts leaves the reader to spot the problem. This
module runs the checks a good analyst would run anyway — concentration, margin
erosion, overdue exposure, dead stock, churn — and states the finding in one
sentence, with the number that triggered it.

Every insight is a pure function of figures already computed for the other
tabs, so the feed can never disagree with the charts.
"""

from odoo import _, models
from odoo.tools import float_round

from .cb_analytics import DEAD_STOCK_DAYS, DORMANT_DAYS

#: Severity ordering used to sort the feed. Highest first.
SEVERITY_RANK = {'danger': 0, 'warning': 1, 'success': 2, 'info': 3}


class CbAnalyticsOverview(models.AbstractModel):
    _inherit = 'cb.analytics'

    def _cb_section_overview(self, opts):
        flow = self._cb_revenue_vs_spend(opts)
        top_customers = self._cb_top_customers(opts)
        products = self._cb_product_rows(opts)
        concentration = self._cb_concentration(top_customers, opts)
        ageing = self._cb_receivable_ageing(opts, 'asset_receivable')
        new_vs_returning = self._cb_new_vs_returning(opts)

        data = {
            'flow': flow,
            'top_customers': top_customers[:5],
            'top_products': products[:5],
            'concentration': concentration,
            'ageing': ageing,
            'new_vs_returning': new_vs_returning,
            'category_mix': self._cb_sales_by_category(opts),
            'largest_invoices': self._cb_largest_invoices(opts)[:5],
        }
        if self._cb_has_model('purchase.order'):
            data['top_suppliers'] = self._cb_top_suppliers(opts)[:5]

        data['insights'] = self._cb_insights(opts, data, products)
        return data

    # ==================================================================
    # Insight engine
    # ==================================================================
    def _cb_insights(self, opts, data, products):
        """Run every check and return the feed, most severe first.

        Each check is wrapped: an insight that raises must not take the whole
        dashboard down with it, because the charts underneath are still valid.
        """
        checks = (
            self._cb_insight_revenue_trend,
            self._cb_insight_concentration,
            self._cb_insight_overdue,
            self._cb_insight_margin,
            self._cb_insight_product_concentration,
            self._cb_insight_acquisition,
            self._cb_insight_dormant,
            self._cb_insight_dead_stock,
            self._cb_insight_negative_stock,
            self._cb_insight_supplier_risk,
            self._cb_insight_collection,
        )
        insights = []
        for check in checks:
            try:
                result = check(opts, data, products)
            except Exception:  # pragma: no cover - defensive
                self.env.cr.rollback()
                continue
            if result:
                insights.extend(result if isinstance(result, list) else [result])

        insights.sort(key=lambda i: SEVERITY_RANK.get(i['level'], 9))
        return insights[:8]

    @staticmethod
    def _cb_insight(level, icon, title, detail, action=None):
        return {'level': level, 'icon': icon, 'title': title,
                'detail': detail, 'action': action}

    # ------------------------------------------------------------------
    def _cb_insight_revenue_trend(self, opts, data, products):
        if not opts['compare']:
            return None
        cur = self._cb_revenue_totals(opts, previous=False)
        prev = self._cb_revenue_totals(opts, previous=True)
        delta = self._cb_delta(cur['revenue'], prev['revenue'])
        if delta is None:
            return None
        if delta <= -15:
            return self._cb_insight(
                'danger', 'fa-arrow-down',
                _("Revenue fell %(pct)s%% versus the previous period",
                  pct=abs(delta)),
                _("%(cur)s this period against %(prev)s before it. Check "
                  "whether a large customer or product line dropped out.",
                  cur=self._cb_money(cur['revenue']),
                  prev=self._cb_money(prev['revenue'])),
            )
        if delta >= 15:
            return self._cb_insight(
                'success', 'fa-arrow-up',
                _("Revenue grew %(pct)s%% versus the previous period", pct=delta),
                _("%(cur)s against %(prev)s. Average invoice is %(avg)s.",
                  cur=self._cb_money(cur['revenue']),
                  prev=self._cb_money(prev['revenue']),
                  avg=self._cb_money(cur['avg_invoice'])),
            )
        return None

    def _cb_insight_concentration(self, opts, data, products):
        conc = data['concentration']
        if conc['customer_count'] < 3:
            return None
        if conc['top1'] >= 35:
            top = data['top_customers'][0] if data['top_customers'] else None
            return self._cb_insight(
                'danger', 'fa-user',
                _("%(pct)s%% of revenue comes from one customer", pct=conc['top1']),
                _("%(name)s alone accounts for %(pct)s%% of the period's "
                  "revenue. Losing them would be material.",
                  name=top['name'] if top else _("One customer"),
                  pct=conc['top1']),
            )
        if conc['level'] == 'high':
            return self._cb_insight(
                'warning', 'fa-users',
                _("Customer base is highly concentrated"),
                _("The top 5 customers are %(pct)s%% of revenue (HHI "
                  "%(hhi)s). Broadening the base reduces the risk.",
                  pct=conc['top5'], hhi=int(conc['hhi'])),
            )
        return None

    def _cb_insight_overdue(self, opts, data, products):
        ageing = data['ageing']
        if not ageing['total']:
            return None
        overdue = ageing['overdue']
        if overdue <= 0:
            return None
        share = overdue / ageing['total'] * 100.0
        worst = next((b for b in reversed(ageing['buckets'])
                      if b['key'] == 'b_90_plus'), None)
        if worst and worst['amount'] > 0:
            return self._cb_insight(
                'danger', 'fa-exclamation-triangle',
                _("%(amount)s is more than 90 days overdue",
                  amount=self._cb_money(worst['amount'])),
                _("Total overdue receivable is %(overdue)s, which is "
                  "%(share)s%% of everything outstanding.",
                  overdue=self._cb_money(overdue),
                  share=float_round(share, precision_digits=1)),
            )
        if share >= 30:
            return self._cb_insight(
                'warning', 'fa-clock-o',
                _("%(share)s%% of receivables are past due",
                  share=float_round(share, precision_digits=1)),
                _("%(overdue)s of %(total)s outstanding is overdue.",
                  overdue=self._cb_money(overdue),
                  total=self._cb_money(ageing['total'])),
            )
        return None

    def _cb_insight_margin(self, opts, data, products):
        priced = [p for p in products if p['has_cost'] and p['revenue'] > 0]
        if not priced:
            return None
        losing = [p for p in priced if p['margin'] < 0]
        if losing:
            loss = sum(p['margin'] for p in losing)
            worst = min(losing, key=lambda p: p['margin'])
            return self._cb_insight(
                'danger', 'fa-tag',
                _("%(count)s product(s) sold below cost", count=len(losing)),
                _("They cost %(loss)s in gross margin this period. The worst "
                  "is %(name)s at %(amount)s.",
                  loss=self._cb_money(abs(loss)), name=worst['name'],
                  amount=self._cb_money(worst['margin'])),
            )
        totals = self._cb_margin_totals(opts)
        if totals['has_cost'] and totals['margin_pct'] < 15:
            return self._cb_insight(
                'warning', 'fa-percent',
                _("Gross margin is %(pct)s%%",
                  pct=float_round(totals['margin_pct'], precision_digits=1)),
                _("On %(revenue)s of revenue the estimated gross margin is "
                  "%(margin)s. Review pricing or supplier costs.",
                  revenue=self._cb_money(totals['revenue']),
                  margin=self._cb_money(totals['margin'])),
            )
        return None

    def _cb_insight_product_concentration(self, opts, data, products):
        if len(products) < 5:
            return None
        total = sum(p['revenue'] for p in products if p['revenue'] > 0)
        if not total:
            return None
        top3 = sum(p['revenue'] for p in products[:3] if p['revenue'] > 0)
        share = top3 / total * 100.0
        if share >= 60:
            return self._cb_insight(
                'warning', 'fa-cube',
                _("Top 3 products are %(pct)s%% of revenue",
                  pct=float_round(share, precision_digits=1)),
                _("%(names)s carry the period. A supply problem on any of "
                  "them hits revenue directly.",
                  names=', '.join(p['name'] for p in products[:3])),
            )
        return None

    def _cb_insight_acquisition(self, opts, data, products):
        nvr = data['new_vs_returning']
        new, returning = nvr['new'], nvr['returning']
        if not (new['customers'] or returning['customers']):
            return None
        if new['customers'] == 0 and returning['customers'] >= 5:
            return self._cb_insight(
                'warning', 'fa-user-plus',
                _("No new customers this period"),
                _("All %(count)s active customers had bought before. "
                  "Acquisition has stalled.", count=returning['customers']),
            )
        if new['customers'] and nvr['new_revenue_share'] >= 40:
            return self._cb_insight(
                'success', 'fa-user-plus',
                _("%(count)s new customers brought %(pct)s%% of revenue",
                  count=new['customers'], pct=nvr['new_revenue_share']),
                _("New business contributed %(amount)s.",
                  amount=self._cb_money(new['revenue'])),
            )
        return None

    def _cb_insight_dormant(self, opts, data, products):
        dormant = self._cb_dormant_customers(opts)
        if len(dormant) < 3:
            return None
        value = sum(d['lifetime_revenue'] for d in dormant)
        return self._cb_insight(
            'warning', 'fa-user-times',
            _("%(count)s previously active customers have gone quiet",
              count=len(dormant)),
            _("No invoice in over %(days)s days, representing %(value)s of "
              "historic revenue. %(name)s is the largest.",
              days=DORMANT_DAYS, value=self._cb_money(value),
              name=dormant[0]['name']),
        )

    def _cb_insight_dead_stock(self, opts, data, products):
        if not self._cb_has_model('stock.quant'):
            return None
        dead = self._cb_dead_stock(opts)
        if not dead:
            return None
        value = sum(d['value'] for d in dead)
        if value <= 0:
            return None
        return self._cb_insight(
            'warning', 'fa-archive',
            _("%(value)s of stock has not moved in %(days)s days",
              value=self._cb_money(value), days=DEAD_STOCK_DAYS),
            _("%(count)s products are tying up working capital. The largest "
              "is %(name)s.", count=len(dead), name=dead[0]['name']),
        )

    def _cb_insight_negative_stock(self, opts, data, products):
        if not self._cb_has_model('stock.quant'):
            return None
        negative = self._cb_negative_stock(opts)
        if not negative:
            return None
        return self._cb_insight(
            'danger', 'fa-exclamation-circle',
            _("%(count)s products show negative stock", count=len(negative)),
            _("Negative on-hand means deliveries were validated without "
              "receipts. It distorts valuation and reordering. Worst: "
              "%(name)s at %(qty)s.",
              name=negative[0]['name'], qty=negative[0]['qty']),
        )

    def _cb_insight_supplier_risk(self, opts, data, products):
        if not self._cb_has_model('purchase.order'):
            return None
        conc = self._cb_supplier_concentration(opts)
        if conc['supplier_count'] < 3 or conc['top1'] < 50:
            return None
        suppliers = data.get('top_suppliers') or self._cb_top_suppliers(opts)
        name = suppliers[0]['name'] if suppliers else _("One supplier")
        return self._cb_insight(
            'warning', 'fa-truck',
            _("%(pct)s%% of spend goes to a single supplier", pct=conc['top1']),
            _("%(name)s is a single point of failure for supply and leaves "
              "little negotiating room.", name=name),
        )

    def _cb_insight_collection(self, opts, data, products):
        stats = self._cb_collection_stats(opts)
        if not stats['invoiced'] or stats['invoices'] < 3:
            return None
        if stats['avg_days_to_pay'] > 60:
            return self._cb_insight(
                'warning', 'fa-hourglass-half',
                _("Customers take %(days)s days to pay on average",
                  days=stats['avg_days_to_pay']),
                _("%(outstanding)s from this period is still outstanding. "
                  "Tighter terms or earlier reminders would release cash.",
                  outstanding=self._cb_money(stats['outstanding'])),
            )
        if stats['rate'] >= 95:
            return self._cb_insight(
                'success', 'fa-check-circle',
                _("%(rate)s%% of the period's invoices are collected",
                  rate=stats['rate']),
                _("Only %(outstanding)s remains outstanding.",
                  outstanding=self._cb_money(stats['outstanding'])),
            )
        return None

    # ------------------------------------------------------------------
    def _cb_money(self, amount):
        """Format a figure for prose inside an insight.

        Insight text is a translated sentence, so the number has to be
        formatted server-side rather than handed to the client's formatter.
        """
        currency = self.env.company.currency_id
        return currency.format(amount or 0.0)
