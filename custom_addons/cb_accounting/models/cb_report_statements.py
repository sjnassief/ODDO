# -*- coding: utf-8 -*-
"""Balance Sheet and Profit & Loss.

The two statements share a tree builder: a statement is a list of sections,
each section a set of account types, rendered as section → (account group) →
account, with subtotals that roll up.

The only genuinely tricky part is retained earnings on the balance sheet, which
is handled in :meth:`_earnings` and explained there.
"""

from datetime import timedelta

from odoo import _, models
from odoo.tools import float_round

from .cb_account_report import (
    ASSET_TYPES, EQUITY_TYPES, EXPENSE_TYPES, INCOME_TYPES,
    LIABILITY_TYPES, PL_TYPES,
)


class CbReportStatements(models.AbstractModel):
    _inherit = 'cb.account.report'

    # ==================================================================
    # Balance Sheet
    # ==================================================================
    def _build_balance_sheet(self, opts):
        periods = self._periods(opts)
        columns = [self._column(p['key'], p['label']) for p in periods]

        # Balances per account, cumulative to each period's end date.
        # Sign convention: Odoo stores assets as positive balances and
        # liabilities/equity as negative. A balance sheet reads better with
        # both sides positive, so liabilities and equity are negated for
        # display and the totals are built to match.
        per_period = {p['key']: self._account_balances(opts, p, scope='inception')
                      for p in periods}
        all_accounts = set()
        for values in per_period.values():
            all_accounts |= set(values)
        labels = self._account_labels(all_accounts)

        lines = []
        totals = {}

        assets = self._section(
            opts, periods, per_period, labels, lines,
            key='assets', title=_("ASSETS"), types=ASSET_TYPES, sign=1)
        totals['assets'] = assets

        liabilities = self._section(
            opts, periods, per_period, labels, lines,
            key='liabilities', title=_("LIABILITIES"), types=LIABILITY_TYPES,
            sign=-1)

        equity = self._section(
            opts, periods, per_period, labels, lines,
            key='equity', title=_("EQUITY"), types=EQUITY_TYPES, sign=-1,
            extra_rows=self._earnings(opts, periods))

        # LIABILITIES + EQUITY, the figure that must equal ASSETS.
        liab_equity = {p['key']: liabilities[p['key']] + equity[p['key']]
                       for p in periods}
        lines.append(self._line(
            'total_liab_equity', _("TOTAL LIABILITIES + EQUITY"), level=0,
            columns=[self._cell(liab_equity[p['key']]) for p in periods],
            **{'class': 'cb-total cb-total--grand'}))

        # An out-of-balance ledger is a data problem the accountant must see,
        # not something to hide behind a rounding tolerance.
        difference = {p['key']: assets[p['key']] - liab_equity[p['key']]
                      for p in periods}
        if any(abs(v) >= 0.01 for v in difference.values()):
            lines.append(self._line(
                'imbalance', _("⚠ Difference (ledger is unbalanced)"), level=0,
                columns=[self._cell(difference[p['key']], blank_if_zero=False)
                         for p in periods],
                **{'class': 'cb-imbalance'}))

        return columns, lines

    def _earnings(self, opts, periods):
        """Retained earnings rows for the equity section.

        Odoo does not post the year's result to equity until the year is
        closed, so a balance sheet built only from `equity` accounts never
        balances. The profit sitting in income/expense accounts has to be
        carried into equity, split two ways because accountants read them
        differently:

        * **Previous Years Unallocated Earnings** — the net P&L result for
          everything *before* the current fiscal year started.
        * **Current Year Earnings** — the net P&L result from the start of the
          current fiscal year up to the reporting date.

        "Current fiscal year" is relative to each column's own end date, so a
        comparison column against last year splits at *its* year boundary, not
        at today's.
        """
        previous, current = {}, {}
        for period in periods:
            fy_start = self._fiscalyear_start(period['date_to'])

            # Everything before this column's fiscal year began.
            prior = self._type_total(
                opts, {'date_to': fy_start - timedelta(days=1)}, PL_TYPES,
                scope='inception')
            # This column's fiscal year to date.
            ytd = self._type_total(
                opts, {'date_from': fy_start, 'date_to': period['date_to']},
                PL_TYPES, scope='period')

            # P&L accounts carry income as negative; equity reads positive.
            previous[period['key']] = -prior
            current[period['key']] = -ytd

        return [
            ('earnings_previous', _("Previous Years Unallocated Earnings"), previous),
            ('earnings_current', _("Current Year Earnings"), current),
        ]

    # ==================================================================
    # Profit and Loss
    # ==================================================================
    def _build_profit_and_loss(self, opts):
        periods = self._periods(opts)
        columns = [self._column(p['key'], p['label']) for p in periods]

        per_period = {p['key']: self._account_balances(opts, p, scope='period')
                      for p in periods}
        all_accounts = set()
        for values in per_period.values():
            all_accounts |= set(values)
        labels = self._account_labels(all_accounts)

        lines = []

        # Income is stored as credit (negative balance); a P&L reads positive.
        income = self._section(
            opts, periods, per_period, labels, lines,
            key='income', title=_("INCOME"), types=INCOME_TYPES, sign=-1)

        cost_of_revenue = self._section(
            opts, periods, per_period, labels, lines,
            key='cost_of_revenue', title=_("COST OF REVENUE"),
            types=('expense_direct_cost',), sign=1)

        gross = {p['key']: income[p['key']] - cost_of_revenue[p['key']]
                 for p in periods}
        lines.append(self._line(
            'gross_profit', _("GROSS PROFIT"), level=0,
            columns=[self._cell(gross[p['key']]) for p in periods],
            **{'class': 'cb-total'}))
        self._append_margin_row(lines, periods, gross, income,
                                'gross_margin_pct', _("Gross margin %"))

        operating = self._section(
            opts, periods, per_period, labels, lines,
            key='operating_expenses', title=_("OPERATING EXPENSES"),
            types=('expense', 'expense_depreciation'), sign=1)

        net = {p['key']: gross[p['key']] - operating[p['key']] for p in periods}
        lines.append(self._line(
            'net_profit', _("NET PROFIT"), level=0,
            columns=[self._cell(net[p['key']]) for p in periods],
            **{'class': 'cb-total cb-total--grand'}))
        self._append_margin_row(lines, periods, net, income,
                                'net_margin_pct', _("Net margin %"))

        return columns, lines

    def _append_margin_row(self, lines, periods, numerator, denominator, key, label):
        """Margin percentages, which are the point of a P&L comparison.

        Division guarded: a period with no income yields a dash, not 0%, which
        would read as "we made nothing on our sales" rather than "there were no
        sales".
        """
        cells = []
        for period in periods:
            base = denominator[period['key']]
            if not base:
                cells.append({'value': None, 'unit': 'percent'})
            else:
                cells.append(self._cell(
                    numerator[period['key']] / base * 100.0,
                    unit='percent', blank_if_zero=False))
        lines.append(self._line(key, label, level=1, columns=cells,
                                **{'class': 'cb-subtle'}))

    # ==================================================================
    # Shared section builder
    # ==================================================================
    def _section(self, opts, periods, per_period, labels, lines, key, title,
                 types, sign=1, extra_rows=None):
        """Emit a statement section and return its per-period totals.

        `sign` flips the stored ledger sign so each statement reads the way an
        accountant expects (assets positive, liabilities positive, income
        positive) while the arithmetic underneath stays ordinary addition.
        """
        section_total = {p['key']: 0.0 for p in periods}

        # Group accounts by type so the section has readable sub-headings.
        by_type = {}
        for account_id, meta in labels.items():
            if meta['type'] not in types:
                continue
            by_type.setdefault(meta['type'], []).append(account_id)

        header_index = len(lines)
        lines.append(None)  # placeholder, filled once totals are known

        type_labels = dict(
            self.env['account.account']._fields['account_type']
            ._description_selection(self.env)
        )

        for account_type in types:
            account_ids = by_type.get(account_type) or []
            if not account_ids:
                continue

            group_total = {p['key']: 0.0 for p in periods}
            account_rows = []
            for account_id in sorted(account_ids,
                                     key=lambda a: labels[a]['code']):
                values = {}
                for period in periods:
                    raw = per_period[period['key']].get(account_id, 0.0)
                    values[period['key']] = sign * raw
                    group_total[period['key']] += sign * raw

                if opts['hide_zero'] and not any(
                        abs(v) >= 0.005 for v in values.values()):
                    continue

                account_rows.append(self._line(
                    'account_%s' % account_id,
                    labels[account_id]['label'],
                    level=3,
                    columns=[self._cell(values[p['key']]) for p in periods],
                    model='account.account', res_id=account_id,
                    domain=self._account_domain(opts, account_id),
                    caption=_("Journal items"),
                ))

            if opts['hide_zero'] and not account_rows and not any(
                    abs(v) >= 0.005 for v in group_total.values()):
                continue

            lines.append(self._line(
                'group_%s_%s' % (key, account_type),
                type_labels.get(account_type, account_type),
                level=2,
                columns=[self._cell(group_total[p['key']]) for p in periods],
                **{'class': 'cb-subtotal'}))
            lines.extend(account_rows)

            for period in periods:
                section_total[period['key']] += group_total[period['key']]

        for row_key, row_label, row_values in (extra_rows or []):
            lines.append(self._line(
                row_key, row_label, level=2,
                columns=[self._cell(row_values[p['key']]) for p in periods],
                **{'class': 'cb-subtotal'}))
            for period in periods:
                section_total[period['key']] += row_values[period['key']]

        lines[header_index] = self._line(
            'section_%s' % key, title, level=0,
            columns=[self._cell(section_total[p['key']]) for p in periods],
            **{'class': 'cb-section'})

        return section_total

    # ==================================================================
    # Data access
    # ==================================================================
    def _account_balances(self, opts, period, scope):
        """{account_id: balance} for one period."""
        where, params = self._where(opts, period, scope=scope)
        self.env.cr.execute("""
            SELECT l.account_id, SUM(l.balance) AS balance
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
             WHERE {where}
             GROUP BY l.account_id
        """.format(where=where), params)
        return {r['account_id']: r['balance'] or 0.0
                for r in self.env.cr.dictfetchall()}

    def _type_total(self, opts, period, account_types, scope):
        """Single summed balance over a set of account types."""
        where, params = self._where(opts, period, account_types=account_types,
                                    scope=scope)
        self.env.cr.execute("""
            SELECT COALESCE(SUM(l.balance), 0.0) AS balance
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
             WHERE {where}
        """.format(where=where), params)
        row = self.env.cr.dictfetchone() or {}
        return row.get('balance') or 0.0

    def _account_domain(self, opts, account_id):
        """Drill-through domain onto the journal items behind a figure.

        Mirrors the report's own WHERE clause so the list the accountant opens
        adds up to the number they clicked.
        """
        domain = [
            ('account_id', '=', account_id),
            ('parent_state', 'in', list(self._states(opts))),
            ('company_id', 'in', opts['company_ids']),
            ('date', '<=', str(opts['date_to'])),
        ]
        if opts['scope'] != 'inception':
            domain.append(('date', '>=', str(opts['date_from'])))
        if opts['journal_ids']:
            domain.append(('journal_id', 'in', opts['journal_ids']))
        return domain
