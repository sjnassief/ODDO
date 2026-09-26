# -*- coding: utf-8 -*-
"""Tax Report and Journal Audit."""

from odoo import _, models

from .cb_account_report import MAX_DETAIL_LINES


class CbReportTaxJournal(models.AbstractModel):
    _inherit = 'cb.account.report'

    # ==================================================================
    # Tax report
    # ==================================================================
    def _build_tax_report(self, opts):
        """Net base and tax amount per tax, split into sales and purchases.

        Two different queries, because base and tax live on different rows:

        * **Tax amount** is the balance of the lines whose `tax_line_id` points
          at the tax — the lines Odoo generates *for* the tax.
        * **Net base** is the balance of the ordinary lines that *carry* the
          tax, joined through `account_move_line_account_tax_rel`.

        Deriving the base from `tax_base_amount` on the tax lines instead would
        double-count any tax with more than one repartition line, so the m2m is
        used even though it costs a join.
        """
        columns = [
            self._column('net', _("Net")),
            self._column('tax', _("Tax")),
        ]
        period = {'date_from': opts['date_from'], 'date_to': opts['date_to']}

        tax_amounts = self._tax_amounts(opts, period)
        net_amounts = self._tax_net(opts, period)

        tax_ids = set(tax_amounts) | set(net_amounts)
        taxes = self.env['account.tax'].browse(list(tax_ids)).exists()
        by_use = {'sale': [], 'purchase': [], 'none': []}
        for tax in taxes:
            by_use.setdefault(tax.type_tax_use, by_use['none']).append(tax)

        section_titles = {
            'sale': _("SALES"),
            'purchase': _("PURCHASES"),
            'none': _("OTHER"),
        }

        lines = []
        for use in ('sale', 'purchase', 'none'):
            taxes_in_section = by_use.get(use) or []
            if not taxes_in_section:
                continue

            rows = []
            net_total = tax_total = 0.0
            for tax in sorted(taxes_in_section, key=lambda t: t.name or ''):
                # Sales tax and its base are credits (negative balances); a tax
                # return reads them positive.
                sign = -1 if use == 'sale' else 1
                net = sign * net_amounts.get(tax.id, 0.0)
                amount = sign * tax_amounts.get(tax.id, 0.0)
                if opts['hide_zero'] and abs(net) < 0.005 and abs(amount) < 0.005:
                    continue
                net_total += net
                tax_total += amount
                rows.append(self._line(
                    'tax_%s' % tax.id, tax.name, level=2,
                    columns=[self._cell(net), self._cell(amount)],
                    model='account.tax', res_id=tax.id,
                    domain=self._tax_domain(opts, tax.id),
                    caption=_("Journal items"),
                ))

            if not rows:
                continue
            lines.append(self._line(
                'section_%s' % use, section_titles[use], level=0,
                columns=[self._cell(net_total), self._cell(tax_total)],
                **{'class': 'cb-section'}))
            lines.extend(rows)

        # Tax due = output tax on sales − input tax on purchases.
        sale_tax = -sum(v for k, v in tax_amounts.items()
                        if k in {t.id for t in by_use.get('sale') or []})
        purchase_tax = sum(v for k, v in tax_amounts.items()
                           if k in {t.id for t in by_use.get('purchase') or []})
        lines.append(self._line(
            'tax_due', _("TAX PAYABLE (sales tax − purchase tax)"), level=0,
            columns=[{'value': None, 'unit': 'currency'},
                     self._cell(sale_tax - purchase_tax)],
            **{'class': 'cb-total cb-total--grand'}))

        return columns, lines

    def _tax_amounts(self, opts, period):
        where, params = self._where(
            opts, period, extra="l.tax_line_id IS NOT NULL", scope='period')
        self.env.cr.execute("""
            SELECT l.tax_line_id AS tax_id, COALESCE(SUM(l.balance), 0.0) AS amount
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
             WHERE {where}
             GROUP BY l.tax_line_id
        """.format(where=where), params)
        return {r['tax_id']: r['amount'] or 0.0
                for r in self.env.cr.dictfetchall()}

    def _tax_net(self, opts, period):
        where, params = self._where(opts, period, scope='period')
        self.env.cr.execute("""
            SELECT rel.account_tax_id AS tax_id,
                   COALESCE(SUM(l.balance), 0.0) AS amount
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
              JOIN account_move_line_account_tax_rel rel
                ON rel.account_move_line_id = l.id
             WHERE {where}
             GROUP BY rel.account_tax_id
        """.format(where=where), params)
        return {r['tax_id']: r['amount'] or 0.0
                for r in self.env.cr.dictfetchall()}

    def _tax_domain(self, opts, tax_id):
        return [
            '|', ('tax_line_id', '=', tax_id), ('tax_ids', 'in', [tax_id]),
            ('parent_state', 'in', list(self._states(opts))),
            ('company_id', 'in', opts['company_ids']),
            ('date', '>=', str(opts['date_from'])),
            ('date', '<=', str(opts['date_to'])),
        ]

    # ==================================================================
    # Journal audit
    # ==================================================================
    def _build_journal_report(self, opts):
        """Entries per journal, foldable down to the individual moves.

        This is the report an auditor asks for: every posting in a journal for
        a period, with its debit and credit totals.
        """
        columns = [
            self._column('date', _("Date"), unit='date', align='left'),
            self._column('entry', _("Entry"), unit='text', align='left'),
            self._column('partner', _("Partner"), unit='text', align='left'),
            self._column('debit', _("Debit")),
            self._column('credit', _("Credit")),
        ]
        period = {'date_from': opts['date_from'], 'date_to': opts['date_to']}

        where, params = self._where(opts, period, scope='period')
        self.env.cr.execute("""
            SELECT l.journal_id,
                   COALESCE(SUM(l.debit), 0.0)  AS debit,
                   COALESCE(SUM(l.credit), 0.0) AS credit,
                   COUNT(DISTINCT l.move_id)    AS entries
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
             WHERE {where}
             GROUP BY l.journal_id
        """.format(where=where), params)
        groups = {r['journal_id']: r for r in self.env.cr.dictfetchall()}
        labels = self._journal_labels(list(groups))

        unfolded = set(opts['unfolded'])
        lines = []
        total_debit = total_credit = 0.0

        for journal_id in sorted(groups, key=lambda j: labels.get(j) or ''):
            data = groups[journal_id]
            total_debit += data['debit']
            total_credit += data['credit']
            line_id = 'journal_%s' % journal_id
            is_open = opts['unfold_all'] or line_id in unfolded

            lines.append(self._line(
                line_id, labels.get(journal_id) or _("(unknown journal)"),
                level=1,
                columns=[
                    {'value': None, 'unit': 'date'},
                    {'value': _("%(count)s entries", count=data['entries']),
                     'unit': 'text'},
                    {'value': None, 'unit': 'text'},
                    self._cell(data['debit']),
                    self._cell(data['credit']),
                ],
                unfoldable=True, unfolded=is_open,
                model='account.journal', res_id=journal_id,
                domain=self._ledger_domain(opts) + [('journal_id', '=', journal_id)],
                caption=_("Journal items"),
            ))

            if is_open:
                lines.extend(self._journal_details(opts, period, journal_id, line_id))

        lines.append(self._line(
            'total', _("TOTAL"), level=0,
            columns=[
                {'value': None, 'unit': 'date'},
                {'value': None, 'unit': 'text'},
                {'value': None, 'unit': 'text'},
                self._cell(total_debit),
                self._cell(total_credit),
            ],
            **{'class': 'cb-total cb-total--grand'}))

        return columns, lines

    def _journal_details(self, opts, period, journal_id, parent_id):
        where, params = self._where(opts, period, extra="l.journal_id = %s",
                                    params=[journal_id], scope='period')
        self.env.cr.execute("""
            SELECT m.id, m.name, MIN(l.date) AS date,
                   COALESCE(SUM(l.debit), 0.0)  AS debit,
                   COALESCE(SUM(l.credit), 0.0) AS credit,
                   MAX(l.partner_id)            AS partner_id,
                   m.state
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
              JOIN account_move m ON m.id = l.move_id
             WHERE {where}
             GROUP BY m.id, m.name, m.state
             ORDER BY MIN(l.date), m.name
             LIMIT %s
        """.format(where=where), params + [MAX_DETAIL_LINES])
        rows = self.env.cr.dictfetchall()
        partner_labels = self._partner_labels({r['partner_id'] for r in rows})

        lines = []
        for row in rows:
            name = row['name'] or _("(draft)")
            if row['state'] == 'draft':
                name = '%s — %s' % (name, _("draft"))
            lines.append(self._line(
                # Scoped to the parent so line ids stay unique report-wide.
                '%s_move_%s' % (parent_id, row['id']), '', level=2,
                columns=[
                    {'value': str(row['date']), 'unit': 'date'},
                    {'value': name, 'unit': 'text'},
                    {'value': partner_labels.get(row['partner_id']) or '',
                     'unit': 'text'},
                    self._cell(row['debit']),
                    self._cell(row['credit']),
                ],
                parent_id=parent_id,
                model='account.move', res_id=row['id'],
                caption=_("Open entry"),
                **{'class': 'cb-detail'}))
        return lines
