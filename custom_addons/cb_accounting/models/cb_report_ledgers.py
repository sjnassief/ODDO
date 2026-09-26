# -*- coding: utf-8 -*-
"""Trial Balance, General Ledger and Partner Ledger.

These are the reports an accountant actually works in, so all three are
foldable: the top level stays small and readable, and detail is fetched only
for the rows that get opened. A General Ledger over a full year is routinely
hundreds of thousands of journal items — rendering them all is not a feature.
"""

from odoo import _, models
from odoo.tools import float_round

from .cb_account_report import MAX_DETAIL_LINES


class CbReportLedgers(models.AbstractModel):
    _inherit = 'cb.account.report'

    # ==================================================================
    # Trial Balance
    # ==================================================================
    def _build_trial_balance(self, opts):
        """Opening + movements + closing, per account.

        The opening balance is cumulative from inception to the day before
        `date_from`, which is what makes the three columns reconcile:
        opening + debit − credit = closing.
        """
        period = {'date_from': opts['date_from'], 'date_to': opts['date_to']}
        columns = [
            self._column('initial', _("Initial Balance")),
            self._column('debit', _("Debit")),
            self._column('credit', _("Credit")),
            self._column('balance', _("End Balance")),
        ]

        movements = self._account_movements(opts, period)
        opening = self._account_openings(opts, period)

        account_ids = set(movements) | set(opening)
        labels = self._account_labels(account_ids)

        lines = []
        totals = {'initial': 0.0, 'debit': 0.0, 'credit': 0.0, 'balance': 0.0}

        for account_id in sorted(account_ids,
                                 key=lambda a: labels.get(a, {}).get('code', '')):
            meta = labels.get(account_id)
            if not meta:
                continue
            initial = opening.get(account_id, 0.0)
            move = movements.get(account_id) or {}
            debit = move.get('debit', 0.0)
            credit = move.get('credit', 0.0)
            balance = initial + debit - credit

            if opts['hide_zero'] and not any(
                    abs(v) >= 0.005 for v in (initial, debit, credit, balance)):
                continue

            totals['initial'] += initial
            totals['debit'] += debit
            totals['credit'] += credit
            totals['balance'] += balance

            lines.append(self._line(
                'account_%s' % account_id, meta['label'], level=1,
                columns=[
                    self._cell(initial),
                    self._cell(debit),
                    self._cell(credit),
                    self._cell(balance),
                ],
                model='account.account', res_id=account_id,
                domain=self._ledger_domain(opts, account_id=account_id),
                caption=_("Journal items"),
            ))

        lines.append(self._line(
            'total', _("TOTAL"), level=0,
            columns=[
                self._cell(totals['initial']),
                self._cell(totals['debit']),
                self._cell(totals['credit']),
                self._cell(totals['balance']),
            ],
            **{'class': 'cb-total cb-total--grand'}))

        return columns, lines

    def _account_movements(self, opts, period):
        where, params = self._where(opts, period, scope='period')
        self.env.cr.execute("""
            SELECT l.account_id,
                   COALESCE(SUM(l.debit), 0.0)  AS debit,
                   COALESCE(SUM(l.credit), 0.0) AS credit
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
             WHERE {where}
             GROUP BY l.account_id
        """.format(where=where), params)
        return {r['account_id']: {'debit': r['debit'], 'credit': r['credit']}
                for r in self.env.cr.dictfetchall()}

    def _account_openings(self, opts, period):
        """Cumulative balance strictly before the period start."""
        from datetime import timedelta
        pseudo = {'date_to': period['date_from'] - timedelta(days=1)}
        where, params = self._where(opts, pseudo, scope='inception')
        self.env.cr.execute("""
            SELECT l.account_id, COALESCE(SUM(l.balance), 0.0) AS balance
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
             WHERE {where}
             GROUP BY l.account_id
        """.format(where=where), params)
        return {r['account_id']: r['balance'] or 0.0
                for r in self.env.cr.dictfetchall()}

    # ==================================================================
    # General Ledger
    # ==================================================================
    def _build_general_ledger(self, opts):
        return self._build_ledger(opts, group='account')

    def _build_partner_ledger(self, opts):
        return self._build_ledger(opts, group='partner')

    def _build_ledger(self, opts, group):
        """Foldable ledger, grouped by account or by partner.

        Detail lines are loaded only for unfolded groups. The alternative —
        sending everything and folding in the browser — moves a year of journal
        items over the wire to hide most of them.
        """
        period = {'date_from': opts['date_from'], 'date_to': opts['date_to']}
        columns = [
            self._column('date', _("Date"), unit='date', align='left'),
            self._column('move', _("Entry"), unit='text', align='left'),
            self._column('label', _("Label"), unit='text', align='left'),
            self._column('counterpart', _("Account"), unit='text', align='left'),
            self._column('debit', _("Debit")),
            self._column('credit', _("Credit")),
            self._column('balance', _("Balance")),
        ]

        if group == 'partner':
            # A partner ledger is only meaningful on the accounts that carry a
            # partner balance; everything else has no counterparty.
            account_types = ('asset_receivable', 'liability_payable')
            groups = self._ledger_groups(opts, period, 'partner', account_types)
            labels = self._partner_labels(list(groups))
            openings = self._ledger_openings(opts, period, 'partner', account_types)
        else:
            account_types = None
            groups = self._ledger_groups(opts, period, 'account', None)
            labels = {k: v['label']
                      for k, v in self._account_labels(list(groups)).items()}
            openings = self._ledger_openings(opts, period, 'account', None)

        unfolded = set(opts['unfolded'])
        lines = []
        detail_budget = MAX_DETAIL_LINES
        truncated = False

        sort_key = (lambda gid: (labels.get(gid) or '').lower())
        for group_id in sorted(groups, key=sort_key):
            data = groups[group_id]
            opening = openings.get(group_id, 0.0)
            closing = opening + data['debit'] - data['credit']

            if opts['hide_zero'] and not any(
                    abs(v) >= 0.005
                    for v in (opening, data['debit'], data['credit'], closing)):
                continue

            line_id = '%s_%s' % (group, group_id or 0)
            is_open = opts['unfold_all'] or line_id in unfolded

            lines.append(self._line(
                line_id, labels.get(group_id) or _("(unknown)"), level=1,
                columns=[
                    {'value': None, 'unit': 'date'},
                    {'value': None, 'unit': 'text'},
                    {'value': _("Opening: %s", self._fmt(opening)), 'unit': 'text'},
                    {'value': None, 'unit': 'text'},
                    self._cell(data['debit']),
                    self._cell(data['credit']),
                    self._cell(closing),
                ],
                unfoldable=True, unfolded=is_open,
                model=('res.partner' if group == 'partner' else 'account.account'),
                res_id=group_id or None,
                domain=self._ledger_domain(
                    opts,
                    account_id=(group_id if group == 'account' else None),
                    partner_id=(group_id if group == 'partner' else None),
                    account_types=account_types),
                caption=_("Journal items"),
            ))

            if not is_open:
                continue
            if detail_budget <= 0:
                truncated = True
                continue

            details, more = self._ledger_details(
                opts, period, group, group_id, account_types,
                running=opening, limit=detail_budget, parent_id=line_id)
            detail_budget -= len(details)
            truncated = truncated or more
            lines.extend(details)

        if truncated:
            lines.append(self._line(
                'truncated',
                _("Only the first %(count)s detail lines are shown. Narrow the "
                  "period or filter by journal to see the rest.",
                  count=MAX_DETAIL_LINES),
                level=1, columns=[{'value': None, 'unit': 'text'}] * len(columns),
                **{'class': 'cb-warning'}))

        return columns, lines

    def _ledger_groups(self, opts, period, group, account_types):
        column = 'partner_id' if group == 'partner' else 'account_id'
        where, params = self._where(opts, period, scope='period',
                                    account_types=account_types)
        self.env.cr.execute("""
            SELECT l.{column} AS gid,
                   COALESCE(SUM(l.debit), 0.0)  AS debit,
                   COALESCE(SUM(l.credit), 0.0) AS credit
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
             WHERE {where}
             GROUP BY l.{column}
        """.format(column=column, where=where), params)
        return {r['gid']: {'debit': r['debit'], 'credit': r['credit']}
                for r in self.env.cr.dictfetchall()}

    def _ledger_openings(self, opts, period, group, account_types):
        from datetime import timedelta
        column = 'partner_id' if group == 'partner' else 'account_id'
        pseudo = {'date_to': period['date_from'] - timedelta(days=1)}
        where, params = self._where(opts, pseudo, scope='inception',
                                    account_types=account_types)
        self.env.cr.execute("""
            SELECT l.{column} AS gid, COALESCE(SUM(l.balance), 0.0) AS balance
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
             WHERE {where}
             GROUP BY l.{column}
        """.format(column=column, where=where), params)
        return {r['gid']: r['balance'] or 0.0
                for r in self.env.cr.dictfetchall()}

    def _ledger_details(self, opts, period, group, group_id, account_types,
                        running, limit, parent_id):
        """Journal items under one group, with a running balance.

        The running balance is accumulated in Python rather than with a window
        function so that it continues from the opening balance — a SQL
        `SUM() OVER` would restart at zero each period and disagree with the
        group's closing figure.
        """
        column = 'partner_id' if group == 'partner' else 'account_id'
        if group_id:
            extra, extra_params = "l.%s = %%s" % column, [group_id]
        else:
            extra, extra_params = "l.%s IS NULL" % column, []

        where, params = self._where(opts, period, extra=extra,
                                    params=extra_params, scope='period',
                                    account_types=account_types)
        self.env.cr.execute("""
            SELECT l.id, l.date, l.name AS label, l.ref,
                   l.debit, l.credit, l.move_id, l.account_id, l.partner_id,
                   l.matching_number,
                   m.name AS move_name
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
             ORDER BY l.date, l.move_id, l.id
             LIMIT %s
        """.format(where=where), params + [limit + 1])
        rows = self.env.cr.dictfetchall()
        more = len(rows) > limit
        rows = rows[:limit]

        # Counterpart label differs by report: in a General Ledger the account
        # is the group, so the useful column is the partner, and vice versa.
        if group == 'partner':
            side_labels = {k: v['label'] for k, v in
                           self._account_labels({r['account_id'] for r in rows}).items()}
            side_key = 'account_id'
        else:
            side_labels = self._partner_labels({r['partner_id'] for r in rows})
            side_key = 'partner_id'

        details = []
        for row in rows:
            running += (row['debit'] or 0.0) - (row['credit'] or 0.0)
            label = row['label'] or row['ref'] or ''
            if row['matching_number']:
                label = '%s (%s)' % (label, row['matching_number']) if label \
                    else row['matching_number']
            details.append(self._line(
                # Scoped to the parent: a line id must be unique across the
                # whole report, because the client keys rows and fold state on it.
                '%s_aml_%s' % (parent_id, row['id']), '', level=2,
                columns=[
                    {'value': str(row['date']), 'unit': 'date'},
                    {'value': row['move_name'] or '', 'unit': 'text'},
                    {'value': label, 'unit': 'text'},
                    {'value': side_labels.get(row[side_key]) or '', 'unit': 'text'},
                    self._cell(row['debit']),
                    self._cell(row['credit']),
                    self._cell(running, blank_if_zero=False),
                ],
                parent_id=parent_id,
                model='account.move', res_id=row['move_id'],
                caption=_("Open entry"),
                **{'class': 'cb-detail'}))
        return details, more

    # ==================================================================
    # Shared
    # ==================================================================
    def _ledger_domain(self, opts, account_id=None, partner_id=None,
                       account_types=None):
        domain = [
            ('parent_state', 'in', list(self._states(opts))),
            ('company_id', 'in', opts['company_ids']),
            ('date', '>=', str(opts['date_from'])),
            ('date', '<=', str(opts['date_to'])),
        ]
        if account_id:
            domain.append(('account_id', '=', account_id))
        if partner_id:
            domain.append(('partner_id', '=', partner_id))
        if account_types:
            domain.append(('account_id.account_type', 'in', list(account_types)))
        if opts['journal_ids']:
            domain.append(('journal_id', 'in', opts['journal_ids']))
        return domain

    def _fmt(self, amount):
        """Format money for text embedded inside a cell."""
        return self.env.company.currency_id.format(
            float_round(amount or 0.0, precision_digits=2))
