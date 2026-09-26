# -*- coding: utf-8 -*-
"""Aged Receivable and Aged Payable.

Both answer "who owes what, and for how long" — the collections and
cash-planning report. They are snapshots: everything still unreconciled as of
`date_to`, bucketed by how far past its due date it is.
"""

from odoo import _, models

from .cb_account_report import AGE_BUCKETS, MAX_DETAIL_LINES


class CbReportAged(models.AbstractModel):
    _inherit = 'cb.account.report'

    def _build_aged_receivable(self, opts):
        return self._build_aged(opts, 'asset_receivable', sign=1)

    def _build_aged_payable(self, opts):
        # Payables are credits; negate so "we owe 5 000" reads as +5 000.
        return self._build_aged(opts, 'liability_payable', sign=-1)

    def _build_aged(self, opts, account_type, sign):
        labels = {
            'not_due': _("Not due"),
            'b_0_30': _("1 – 30"),
            'b_30_60': _("31 – 60"),
            'b_60_90': _("61 – 90"),
            'b_90_120': _("91 – 120"),
            'b_120_plus': _("120+"),
        }
        columns = [self._column(key, labels[key]) for key, _lo, _hi in AGE_BUCKETS]
        columns.append(self._column('total', _("Total")))

        rows = self._aged_rows(opts, account_type)

        # Aggregate per partner in Python: the bucket a line falls into is a
        # function of date arithmetic that is far clearer here than as six
        # correlated CASE expressions, and the row count is bounded by the
        # number of open items, not by the ledger size.
        per_partner = {}
        for row in rows:
            bucket = self._bucket_of(row['days'])
            entry = per_partner.setdefault(
                row['partner_id'],
                {key: 0.0 for key, _lo, _hi in AGE_BUCKETS})
            entry[bucket] = entry.get(bucket, 0.0) + sign * (row['amount'] or 0.0)

        partner_labels = self._partner_labels(list(per_partner))
        unfolded = set(opts['unfolded'])

        lines = []
        totals = {key: 0.0 for key, _lo, _hi in AGE_BUCKETS}
        grand_total = 0.0

        ordered = sorted(
            per_partner.items(),
            key=lambda kv: -sum(kv[1].values()))
        for partner_id, buckets in ordered:
            row_total = sum(buckets.values())
            if opts['hide_zero'] and abs(row_total) < 0.005:
                continue
            for key in totals:
                totals[key] += buckets.get(key, 0.0)
            grand_total += row_total

            line_id = 'partner_%s' % (partner_id or 0)
            is_open = opts['unfold_all'] or line_id in unfolded
            lines.append(self._line(
                line_id, partner_labels.get(partner_id) or _("(no partner)"),
                level=1,
                columns=[self._cell(buckets.get(key, 0.0))
                         for key, _lo, _hi in AGE_BUCKETS]
                        + [self._cell(row_total)],
                unfoldable=True, unfolded=is_open,
                model='res.partner', res_id=partner_id or None,
                domain=self._aged_domain(opts, account_type, partner_id),
                caption=_("Open items"),
            ))

            if is_open:
                lines.extend(self._aged_details(
                    opts, account_type, partner_id, sign, line_id))

        lines.append(self._line(
            'total', _("TOTAL"), level=0,
            columns=[self._cell(totals[key]) for key, _lo, _hi in AGE_BUCKETS]
                    + [self._cell(grand_total)],
            **{'class': 'cb-total cb-total--grand'}))

        return columns, lines

    # ------------------------------------------------------------------
    def _aged_rows(self, opts, account_type):
        """Open residuals as of `date_to`, with their age in days.

        `reconciled IS NOT TRUE` rather than `= false`: the column is nullable
        on rows written before the compute stored a value, and `= false` would
        silently drop them from the ageing.

        Age is measured from `date_maturity` (the due date) and falls back to
        the posting date, which is what Odoo itself does when a line has no
        payment term.
        """
        where, params = self._where(
            opts, {'date_to': opts['date_to']},
            extra="l.reconciled IS NOT TRUE AND l.amount_residual != 0",
            account_types=(account_type,), scope='inception')
        self.env.cr.execute("""
            SELECT l.partner_id,
                   l.amount_residual AS amount,
                   (%s - COALESCE(l.date_maturity, l.date))::int AS days
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
             WHERE {where}
        """.format(where=where), [opts['date_to']] + params)
        return self.env.cr.dictfetchall()

    def _aged_details(self, opts, account_type, partner_id, sign, parent_id):
        """The individual open invoices behind a partner's ageing row."""
        if partner_id:
            extra, extra_params = "l.partner_id = %s", [partner_id]
        else:
            extra, extra_params = "l.partner_id IS NULL", []
        extra += " AND l.reconciled IS NOT TRUE AND l.amount_residual != 0"

        where, params = self._where(
            opts, {'date_to': opts['date_to']}, extra=extra,
            params=extra_params, account_types=(account_type,),
            scope='inception')
        self.env.cr.execute("""
            SELECT l.id, l.date, l.date_maturity, l.amount_residual AS amount,
                   l.move_id, m.name AS move_name,
                   (%s - COALESCE(l.date_maturity, l.date))::int AS days
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
             ORDER BY COALESCE(l.date_maturity, l.date)
             LIMIT %s
        """.format(where=where),
            [opts['date_to']] + params + [MAX_DETAIL_LINES])

        lines = []
        for row in self.env.cr.dictfetchall():
            bucket = self._bucket_of(row['days'])
            cells = []
            for key, _lo, _hi in AGE_BUCKETS:
                cells.append(self._cell(sign * (row['amount'] or 0.0))
                             if key == bucket
                             else {'value': None, 'unit': 'currency'})
            cells.append(self._cell(sign * (row['amount'] or 0.0)))
            due = row['date_maturity'] or row['date']
            lines.append(self._line(
                # Scoped to the parent: a line id must be unique across the
                # whole report, because the client keys rows and fold state on it.
                '%s_aml_%s' % (parent_id, row['id']),
                '%s — %s' % (row['move_name'] or '', _("due %s", due)),
                level=2, columns=cells, parent_id=parent_id,
                model='account.move', res_id=row['move_id'],
                caption=_("Open entry"),
                **{'class': 'cb-detail'}))
        return lines

    @staticmethod
    def _bucket_of(days):
        days = days or 0
        for key, low, high in AGE_BUCKETS:
            if (low is None or days > low) and (high is None or days <= high):
                return key
        return AGE_BUCKETS[-1][0]

    def _aged_domain(self, opts, account_type, partner_id):
        return [
            ('account_id.account_type', '=', account_type),
            ('partner_id', '=', partner_id or False),
            ('reconciled', '=', False),
            ('parent_state', 'in', list(self._states(opts))),
            ('company_id', 'in', opts['company_ids']),
            ('date', '<=', str(opts['date_to'])),
        ]
