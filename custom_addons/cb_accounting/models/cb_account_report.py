# -*- coding: utf-8 -*-
"""CareerBook Accounting — financial report engine.

Why this exists
---------------
Odoo *Community* ships the `account.report` **definition** models but no engine
that renders them, and no statutory report data beyond three tax-report shells.
There is therefore no Trial Balance, General Ledger, Partner Ledger, Profit &
Loss, Balance Sheet, Aged Receivable/Payable or Tax Report anywhere in this
database — those live in the proprietary Enterprise `account_reports` module.
This engine builds them from the ledger directly.

Conventions that hold for every report
--------------------------------------
1. **`account_move_line.date` is the reporting date**, not the invoice date.
   Accounting reports must agree with the posting date, which is what the
   ledger is keyed on and what a fiscal-year lock applies to.

2. **Company currency only.** `debit`, `credit` and `balance` are stored by
   Odoo in company currency, so they aggregate correctly across a
   multi-currency database. `amount_currency` is shown for information on
   line-level reports but never summed across currencies.

3. **Names are never read from SQL.** `account.account.name`,
   `account.tax.name` and `account.journal.name` are `translate=True`, i.e.
   JSONB columns. Selecting them raw returns a JSON blob and ignores the
   user's language, so every label is resolved through the ORM in one
   `browse`.

4. **`off_balance` accounts are excluded** from the balance sheet, P&L and
   trial balance totals — including them makes the balance sheet not balance.

5. **One generic line shape** (`_line`) for all reports, so a single renderer,
   a single XLSX writer and a single PDF template serve everything and cannot
   drift apart.

Security note
-------------
Aggregation is raw SQL, which bypasses `ir.rule`. Access is gated on Odoo's own
accounting groups and re-checked inside the RPC entry point.
"""

import logging
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_round

_logger = logging.getLogger(__name__)

#: Account types that make up each statement section. Ordered for display.
ASSET_TYPES = ('asset_receivable', 'asset_cash', 'asset_current',
               'asset_prepayments', 'asset_non_current', 'asset_fixed')
LIABILITY_TYPES = ('liability_payable', 'liability_credit_card',
                   'liability_current', 'liability_non_current')
EQUITY_TYPES = ('equity', 'equity_unaffected')
INCOME_TYPES = ('income', 'income_other')
EXPENSE_TYPES = ('expense', 'expense_direct_cost', 'expense_depreciation')
PL_TYPES = INCOME_TYPES + EXPENSE_TYPES

#: Never enters a statement total.
EXCLUDED_TYPES = ('off_balance',)

#: Ageing buckets, in days past the due date.
AGE_BUCKETS = [
    ('not_due', None, 0),
    ('b_0_30', 0, 30),
    ('b_30_60', 30, 60),
    ('b_60_90', 60, 90),
    ('b_90_120', 90, 120),
    ('b_120_plus', 120, None),
]

#: Hard ceiling on detail rows returned to the browser in one payload. A
#: General Ledger over a full year can be millions of lines; the client would
#: die long before the user found anything. Folded accounts are the primary
#: defence, this is the backstop.
MAX_DETAIL_LINES = 5000


class CbAccountReport(models.AbstractModel):
    """Read-only financial report engine.

    Abstract: nothing is stored. Every figure is derived live from
    `account.move.line`, so no aggregate can fall out of sync with the ledger
    and correcting history needs no rebuild.
    """

    _name = 'cb.account.report'
    _description = 'CareerBook Financial Report Engine'

    # ==================================================================
    # Report catalogue
    # ==================================================================
    @api.model
    def _reports(self):
        """Report catalogue.

        ``scope`` decides the date window:
          * ``period``    — movements between date_from and date_to (P&L-like)
          * ``inception`` — cumulative up to date_to (balance-sheet-like)
        """
        return {
            'balance_sheet': {
                'name': _("Balance Sheet"),
                'scope': 'inception',
                'comparison': True,
                'hierarchy': True,
                'sequence': 10,
            },
            'profit_and_loss': {
                'name': _("Profit and Loss"),
                'scope': 'period',
                'comparison': True,
                'hierarchy': True,
                'sequence': 20,
            },
            'trial_balance': {
                'name': _("Trial Balance"),
                'scope': 'period',
                'comparison': False,
                'hierarchy': False,
                'sequence': 30,
            },
            'general_ledger': {
                'name': _("General Ledger"),
                'scope': 'period',
                'comparison': False,
                'hierarchy': False,
                'foldable': True,
                'sequence': 40,
            },
            'partner_ledger': {
                'name': _("Partner Ledger"),
                'scope': 'period',
                'comparison': False,
                'hierarchy': False,
                'foldable': True,
                'sequence': 50,
            },
            'aged_receivable': {
                'name': _("Aged Receivable"),
                'scope': 'inception',
                'comparison': False,
                'hierarchy': False,
                'foldable': True,
                'sequence': 60,
            },
            'aged_payable': {
                'name': _("Aged Payable"),
                'scope': 'inception',
                'comparison': False,
                'hierarchy': False,
                'foldable': True,
                'sequence': 70,
            },
            'tax_report': {
                'name': _("Tax Report"),
                'scope': 'period',
                'comparison': False,
                'hierarchy': False,
                'sequence': 80,
            },
            'journal_report': {
                'name': _("Journal Audit"),
                'scope': 'period',
                'comparison': False,
                'hierarchy': False,
                'foldable': True,
                'sequence': 90,
            },
        }

    # ==================================================================
    # Entry point
    # ==================================================================
    @api.model
    def get_report(self, options=None):
        """Build one report.

        :param dict options: see :meth:`_normalise_options`.
        :rtype: dict
        :return: ``{'meta', 'report', 'options', 'columns', 'lines', 'totals'}``
        """
        self._check_access()
        opts = self._normalise_options(options)
        spec = self._reports()[opts['report']]

        builder = getattr(self, '_build_%s' % opts['report'])
        columns, lines = builder(opts)

        return {
            'meta': self._meta(opts),
            'report': {
                'key': opts['report'],
                'name': spec['name'],
                'scope': spec['scope'],
                'supports_comparison': spec.get('comparison', False),
                'supports_hierarchy': spec.get('hierarchy', False),
                'foldable': spec.get('foldable', False),
            },
            'options': self._echo_options(opts),
            'columns': columns,
            'lines': lines,
            'available_reports': [
                {'key': key, 'name': value['name'], 'sequence': value['sequence']}
                for key, value in sorted(self._reports().items(),
                                         key=lambda kv: kv[1]['sequence'])
            ],
        }

    @api.model
    def get_filter_data(self):
        """Journals and a few counters for the filter bar.

        Read through the ORM so `ir.rule` and translated journal names apply —
        this is the one place the user picks values that then reach SQL, and
        offering a journal they cannot read would be a leak.
        """
        self._check_access()
        journals = self.env['account.journal'].search_read(
            [('company_id', 'in', self.env.companies.ids)],
            ['id', 'name', 'code', 'type'], order='type,code',
        )
        return {
            'journals': journals,
            'company_ids': self.env.companies.ids,
        }

    # ==================================================================
    # Access
    # ==================================================================
    def _check_access(self):
        """Gate on Odoo's own accounting groups.

        `get_report` is a public RPC endpoint; restricting only the menu would
        let any employee read the company's full ledger with a crafted call.
        """
        if self.env.su:
            return
        user = self.env.user
        if not (user.has_group('account.group_account_readonly')
                or user.has_group('account.group_account_invoice')
                or user.has_group('account.group_account_user')
                or user.has_group('account.group_account_manager')):
            raise AccessError(_(
                "You need accounting access rights to open the financial "
                "reports. Ask an administrator for the 'Accounting' access "
                "right."
            ))

    def _check_write_access(self):
        """Gate for the quick actions that create or modify entries."""
        if self.env.su:
            return
        if not (self.env.user.has_group('account.group_account_user')
                or self.env.user.has_group('account.group_account_manager')):
            raise AccessError(_(
                "You need the 'Accountant' access right to perform this action."
            ))

    # ==================================================================
    # Options
    # ==================================================================
    @api.model
    def _normalise_options(self, options):
        """Validate and complete client options.

        Everything here reaches SQL, so nothing is trusted: the report key and
        comparison mode are whitelisted, dates are parsed, and id lists are
        coerced to ints.
        """
        options = dict(options or {})
        today = fields.Date.context_today(self)

        report = options.get('report') or 'balance_sheet'
        if report not in self._reports():
            report = 'balance_sheet'
        spec = self._reports()[report]

        preset = options.get('preset') or 'this_month'
        if preset == 'custom':
            date_from = self._to_date(options.get('date_from'))
            date_to = self._to_date(options.get('date_to'))
            if not date_from or not date_to:
                preset, date_from, date_to = 'this_month', None, None
        else:
            date_from = date_to = None
        if date_from is None:
            date_from, date_to = self._preset_range(preset, today)
        if date_from > date_to:
            date_from, date_to = date_to, date_from

        comparison = options.get('comparison') or 'none'
        if comparison not in ('none', 'previous_period', 'previous_year') \
                or not spec.get('comparison'):
            comparison = 'none'
        try:
            comparison_count = int(options.get('comparison_count') or 1)
        except (TypeError, ValueError):
            comparison_count = 1
        comparison_count = max(1, min(comparison_count, 4))

        journal_ids = self._to_id_list(options.get('journal_ids'))
        if journal_ids:
            # Never let an id the user cannot read reach the WHERE clause.
            journal_ids = self.env['account.journal'].browse(journal_ids) \
                .exists().filtered(
                    lambda j: j.company_id.id in self.env.companies.ids).ids

        return {
            'report': report,
            'scope': spec['scope'],
            'preset': preset,
            'date_from': date_from,
            'date_to': date_to,
            'comparison': comparison,
            'comparison_count': comparison_count,
            'all_entries': bool(options.get('all_entries')),
            'journal_ids': journal_ids,
            'hierarchy': bool(options.get('hierarchy', True)) if spec.get('hierarchy') else False,
            'unfold_all': bool(options.get('unfold_all')),
            'unfolded': [str(x) for x in (options.get('unfolded') or [])][:200],
            'hide_zero': bool(options.get('hide_zero', True)),
            'company_ids': self.env.companies.ids or [self.env.company.id],
        }

    @api.model
    def _echo_options(self, opts):
        out = dict(opts)
        out['date_from'] = fields.Date.to_string(opts['date_from'])
        out['date_to'] = fields.Date.to_string(opts['date_to'])
        return out

    @api.model
    def _to_date(self, value):
        if not value:
            return None
        try:
            return fields.Date.to_date(value)
        except (ValueError, TypeError):
            return None

    @api.model
    def _to_id_list(self, value):
        out = []
        for item in (value or []):
            try:
                out.append(int(item))
            except (TypeError, ValueError):
                continue
        return out[:200]

    @api.model
    def _preset_range(self, preset, today):
        company = self.env.company
        if preset == 'this_month':
            return today.replace(day=1), self._month_end(today)
        if preset == 'last_month':
            first = today.replace(day=1) - relativedelta(months=1)
            return first, self._month_end(first)
        if preset == 'this_quarter':
            first = today.replace(month=3 * ((today.month - 1) // 3) + 1, day=1)
            return first, self._month_end(first + relativedelta(months=2))
        if preset == 'last_quarter':
            first = today.replace(month=3 * ((today.month - 1) // 3) + 1, day=1) \
                - relativedelta(months=3)
            return first, self._month_end(first + relativedelta(months=2))
        if preset == 'this_year':
            fy = company.compute_fiscalyear_dates(today)
            return fy['date_from'], fy['date_to']
        if preset == 'last_year':
            fy = company.compute_fiscalyear_dates(today - relativedelta(years=1))
            return fy['date_from'], fy['date_to']
        if preset == 'year_to_date':
            fy = company.compute_fiscalyear_dates(today)
            return fy['date_from'], today
        # Default: current month.
        return today.replace(day=1), self._month_end(today)

    @staticmethod
    def _month_end(day):
        return day + relativedelta(day=31)

    # ------------------------------------------------------------------
    def _periods(self, opts):
        """Column periods: the main one first, then any comparisons.

        A comparison column is a full period in its own right, so every
        measure is computed by the same code path — the comparison cannot
        silently use a different definition of "balance" from the main column.
        """
        periods = [{
            'key': 'p0',
            'label': self._period_label(opts, opts['date_from'], opts['date_to']),
            'date_from': opts['date_from'],
            'date_to': opts['date_to'],
        }]
        if opts['comparison'] == 'none':
            return periods

        date_from, date_to = opts['date_from'], opts['date_to']
        for index in range(1, opts['comparison_count'] + 1):
            if opts['comparison'] == 'previous_year':
                cmp_from = date_from - relativedelta(years=index)
                cmp_to = date_to - relativedelta(years=index)
            else:
                # Previous window of equal length, walked backwards.
                span = (date_to - date_from).days + 1
                cmp_to = date_from - timedelta(days=1 + (index - 1) * span)
                cmp_from = cmp_to - timedelta(days=span - 1)
            periods.append({
                'key': 'p%d' % index,
                'label': self._period_label(opts, cmp_from, cmp_to),
                'date_from': cmp_from,
                'date_to': cmp_to,
            })
        return periods

    def _period_label(self, opts, date_from, date_to):
        if opts['scope'] == 'inception':
            return _("As of %(date)s", date=date_to.strftime('%d %b %Y'))
        return '%s → %s' % (date_from.strftime('%d %b %Y'),
                            date_to.strftime('%d %b %Y'))

    # ==================================================================
    # SQL building blocks
    # ==================================================================
    def _states(self, opts):
        """Which move states count.

        Cancelled entries never do. Draft entries are opt-in, because a report
        including them does not tie to the ledger — the UI labels it.
        """
        return ('posted', 'draft') if opts['all_entries'] else ('posted',)

    def _where(self, opts, period, extra='', params=None, account_types=None,
               scope=None):
        """Shared WHERE clause for every ledger query.

        `l.date` (the posting date) is the reporting date — not the invoice
        date — because that is what the ledger and the fiscal lock are keyed on.
        """
        scope = scope or opts['scope']
        clauses = [
            "l.parent_state IN %s",
            "l.company_id IN %s",
        ]
        args = [tuple(self._states(opts)), tuple(opts['company_ids'])]

        if scope == 'inception':
            clauses.append("l.date <= %s")
            args.append(period['date_to'])
        else:
            clauses.append("l.date BETWEEN %s AND %s")
            args += [period['date_from'], period['date_to']]

        if opts['journal_ids']:
            clauses.append("l.journal_id IN %s")
            args.append(tuple(opts['journal_ids']))

        if account_types is not None:
            clauses.append("a.account_type IN %s")
            args.append(tuple(account_types))
        else:
            clauses.append("a.account_type NOT IN %s")
            args.append(tuple(EXCLUDED_TYPES))

        if extra:
            clauses.append(extra)
            args += list(params or [])

        return " AND ".join(clauses), args

    # ==================================================================
    # Line helpers
    # ==================================================================
    @staticmethod
    def _line(line_id, name, level=1, columns=None, **kw):
        """One report row.

        Every report emits this same shape, which is what lets one renderer,
        one XLSX writer and one PDF template cover nine reports.
        """
        row = {
            'id': str(line_id),
            'name': name,
            'level': level,
            'columns': columns or [],
            'unfoldable': kw.get('unfoldable', False),
            'unfolded': kw.get('unfolded', False),
            'parent_id': kw.get('parent_id'),
            'class': kw.get('class', ''),
            # Drill-through target, resolved by the client.
            'model': kw.get('model'),
            'res_id': kw.get('res_id'),
            'domain': kw.get('domain'),
            'caption': kw.get('caption'),
        }
        return row

    @staticmethod
    def _cell(value, unit='currency', blank_if_zero=True):
        if value is None:
            return {'value': None, 'unit': unit}
        value = float_round(value, precision_digits=2)
        if blank_if_zero and unit == 'currency' and not value:
            # A wall of 0.00 hides the numbers that matter.
            return {'value': 0.0, 'unit': unit, 'blank': True}
        return {'value': value, 'unit': unit}

    def _column(self, key, label, unit='currency', align='right'):
        return {'key': key, 'label': label, 'unit': unit, 'align': align}

    # ------------------------------------------------------------------
    # Name resolution (ORM — never SQL, translated JSONB columns)
    # ------------------------------------------------------------------
    def _account_labels(self, account_ids):
        accounts = self.env['account.account'].browse(list(account_ids)).exists()
        return {
            a.id: {
                'code': a.code or '',
                'name': a.name or '',
                'label': '%s %s' % (a.code or '', a.name or ''),
                'type': a.account_type,
            }
            for a in accounts
        }

    def _partner_labels(self, partner_ids):
        ids = [p for p in partner_ids if p]
        partners = self.env['res.partner'].browse(ids).exists()
        labels = {p.id: p.display_name for p in partners}
        labels[None] = _("(no partner)")
        labels[False] = _("(no partner)")
        return labels

    def _journal_labels(self, journal_ids):
        journals = self.env['account.journal'].browse(list(journal_ids)).exists()
        return {j.id: '%s (%s)' % (j.name, j.code) for j in journals}

    # ==================================================================
    # Meta
    # ==================================================================
    def _meta(self, opts):
        currency = self.env.company.currency_id
        today = fields.Date.context_today(self)
        fy = self.env.company.compute_fiscalyear_dates(today)
        return {
            'currency_id': currency.id,
            'currency_symbol': currency.symbol,
            'currency_position': currency.position,
            'company_name': self.env.company.name,
            'company_ids': opts['company_ids'],
            'multi_company': len(opts['company_ids']) > 1,
            'today': fields.Date.to_string(today),
            'fiscalyear_from': fields.Date.to_string(fy['date_from']),
            'fiscalyear_to': fields.Date.to_string(fy['date_to']),
            'can_edit': (self.env.user.has_group('account.group_account_user')
                         or self.env.user.has_group('account.group_account_manager')),
            'is_manager': self.env.user.has_group('account.group_account_manager'),
            'max_detail_lines': MAX_DETAIL_LINES,
        }

    # ==================================================================
    # Fiscal year helper (used by the balance sheet earnings split)
    # ==================================================================
    def _fiscalyear_start(self, day):
        return self.env.company.compute_fiscalyear_dates(day)['date_from']
