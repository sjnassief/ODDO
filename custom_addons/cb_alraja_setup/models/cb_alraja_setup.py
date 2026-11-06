# -*- coding: utf-8 -*-
"""One button that checks the whole configuration, and one that writes it.

The workshop was configured once by hand, on a database that already had
transactions, and the sequence of steps lived nowhere. This wizard is that
sequence, written down as data:

* ``action_audit`` — reads the database and reports, requirement by requirement,
  what exists and what is missing. It **never** writes.
* ``action_apply`` — creates only what is missing (idempotent: running it twice
  creates nothing the second time), then stores the ids in ``ir.config_parameter``
  so ``cb_b2b_flow`` and ``cb_cheques`` pick them up.

Both actions run under ``sudo()``: the checklist reads (and the apply writes)
journal, analytic, stock and POS configuration, all of which sit behind
accounting / inventory groups that a plain *Settings* administrator does not
have — that is exactly the account a customer's technical admin turned out to
be, and the audit died with *"You are not allowed to access 'Analytic Plans'"*.
The wizard itself is restricted to ``base.group_system`` by its ACL, so
elevating inside it does not widen who can run it.

What it deliberately does **not** do — because the database has movements and
these are the four operations that break one: changing the company currency,
reloading the chart of accounts, switching the costing method, and uninstalling
a module. Those are reported as ``manual`` with the exact instruction instead of
being applied behind the accountant's back.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

B2C = 'الرجاء B2C'
B2B = 'الرجاء B2B'
PLAN_NAME = 'النشاطات'
B2B_LOCATION = 'التوريدات'

#: Journal codes: (code, name, type, activity).
#:
#: **Five characters, no more.** ``account.journal.code`` is ``fields.Char(size=5)``
#: (``addons/account/models/account_journal.py:80``) and ``Char.convert_to_cache``
#: silently truncates — so the obvious ``CSHB2C`` / ``CSHB2B`` pair would both be
#: stored as ``CSHB2``, the second lookup would find the first journal, and B2B
#: would quietly have no cash drawer at all. Hence ``CSH2C`` / ``CSH2B``.
JOURNALS = [
    ('CSH2C', 'خزنة الرجاء B2C', 'cash', 'b2c'),
    ('CSH2B', 'خزنة الرجاء B2B', 'cash', 'b2b'),
    ('BNK2C', 'بنك الرجاء B2C', 'bank', 'b2c'),
    ('BNK2B', 'بنك الرجاء B2B', 'bank', 'b2b'),
    ('SAL2B', 'مبيعات B2B', 'sale', 'b2b'),
    ('POS', 'كاشير الرجاء B2C', 'sale', 'b2c'),
    ('CHQIN', 'شيكات واردة', 'bank', None),
    ('CHQOU', 'شيكات صادرة', 'bank', None),
]

#: Odoo truncates a journal code to this many characters; longer codes collide.
JOURNAL_CODE_SIZE = 5

STATUS = [
    ('ok', 'Ready'),
    ('missing', 'Missing'),
    ('created', 'Created'),
    ('manual', 'To do by hand'),
    ('warning', 'Warning'),
]


class CbAlrajaSetup(models.TransientModel):
    _name = 'cb.alraja.setup'
    _description = 'Alraja for equipment — audit and apply'

    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company)
    audit_only = fields.Boolean(
        string='Audit only', default=True,
        help='On: nothing is written. Off: the missing pieces are created.')
    line_ids = fields.One2many('cb.alraja.setup.line', 'setup_id',
                               string='Checklist', readonly=True)
    summary = fields.Html(string='Summary', compute='_compute_summary', sanitize=False)

    # ================================================================== summary
    @api.depends('line_ids.status')
    def _compute_summary(self):
        for setup in self:
            ok = len(setup.line_ids.filtered(lambda l: l.status in ('ok', 'created')))
            missing = len(setup.line_ids.filtered(lambda l: l.status == 'missing'))
            manual = len(setup.line_ids.filtered(lambda l: l.status == 'manual'))
            warning = len(setup.line_ids.filtered(lambda l: l.status == 'warning'))
            if not setup.line_ids:
                setup.summary = ''
                continue
            setup.summary = _(
                '<p><b>%(ok)s ready</b> · %(missing)s missing · '
                '%(manual)s to do by hand · %(warning)s warnings</p>',
                ok=ok, missing=missing, manual=manual, warning=warning)

    # ============================================================ requirements
    def _analytic_account(self, name):
        return self.env['account.analytic.account'].search([
            ('name', '=', name),
            ('company_id', 'in', [False, self.company_id.id]),
        ], limit=1)

    def _journal(self, code):
        return self.env['account.journal'].search([
            ('code', '=', code),
            ('company_id', '=', self.company_id.id),
        ], limit=1)

    def _plan(self):
        plan = self.env['account.analytic.plan'].search(
            [('name', '=', PLAN_NAME)], limit=1)
        return plan or self.env['account.analytic.plan'].search([], limit=1)

    def _b2b_location(self):
        return self.env['stock.location'].search([
            ('name', '=', B2B_LOCATION),
            ('usage', '=', 'internal'),
            ('company_id', 'in', [False, self.company_id.id]),
        ], limit=1)

    @api.model
    def _check_journal_codes(self):
        too_long = [code for code, _n, _t, _a in JOURNALS
                    if len(code) > JOURNAL_CODE_SIZE]
        if too_long:
            raise UserError(_(
                'Journal codes are limited to %(size)s characters by Odoo; these '
                'are longer and would silently collide: %(codes)s',
                size=JOURNAL_CODE_SIZE, codes=', '.join(too_long)))

    def _requirements(self):
        """The list the wizard walks through, in creation order."""
        self.ensure_one()
        self._check_journal_codes()
        env = self.env
        company = self.company_id
        reqs = []

        # ---- analytic plan & the two activities -----------------------------
        def create_plan():
            return env['account.analytic.plan'].create({'name': PLAN_NAME})

        existing_plan = self._plan()
        reqs.append({
            'code': 'analytic.plan', 'name': 'خطة التحليل «%s»' % PLAN_NAME,
            'kind': 'خطة تحليل', 'find': self._plan, 'create': create_plan,
            'note': (_('Using the plan already in the database: %s', existing_plan.name)
                     if existing_plan and existing_plan.name != PLAN_NAME else ''),
        })

        for code, name in (('b2c', B2C), ('b2b', B2B)):
            def find(account_name=name):
                return self._analytic_account(account_name)

            def create(account_name=name):
                return env['account.analytic.account'].create({
                    'name': account_name,
                    'plan_id': self._plan().id,
                    'company_id': company.id,
                })
            reqs.append({
                'code': 'analytic.%s' % code, 'name': 'مركز تكلفة %s' % name,
                'kind': 'مركز تكلفة', 'find': find, 'create': create,
            })

        # ---- journals --------------------------------------------------------
        for code, name, jtype, activity in JOURNALS:
            def find(jcode=code):
                return self._journal(jcode)

            def create(jcode=code, jname=name, jjournal_type=jtype):
                values = {
                    'name': jname, 'code': jcode, 'type': jjournal_type,
                    'company_id': company.id,
                }
                try:
                    return env['account.journal'].create(values)
                except Exception:                     # noqa: BLE001 — code already taken
                    # Codes are unique per company; a shop that already uses
                    # "POS" keeps its journal and gets a suffixed one.
                    values['code'] = (jcode[:3] + str(company.id))[:JOURNAL_CODE_SIZE]
                    return env['account.journal'].create(values)
            reqs.append({
                'code': 'journal.%s' % code, 'name': '%s (%s)' % (name, code),
                'kind': 'يومية', 'find': find, 'create': create,
            })

        # ---- the B2B shelf ---------------------------------------------------
        def create_location():
            warehouse = env['stock.warehouse'].search(
                [('company_id', '=', company.id)], limit=1)
            if not warehouse:
                raise UserError(_('Create a warehouse for %s first.', company.name))
            return env['stock.location'].create({
                'name': B2B_LOCATION,
                'location_id': warehouse.lot_stock_id.id,
                'usage': 'internal',
                'company_id': company.id,
            })

        reqs.append({
            'code': 'location.b2b', 'name': 'موقع B2B: %s' % B2B_LOCATION,
            'kind': 'موقع مخزون', 'find': self._b2b_location, 'create': create_location,
        })

        # ---- POS -------------------------------------------------------------
        def find_pos():
            return env['pos.config'].search([
                ('name', '=like', B2C + '%'),
                ('company_id', '=', company.id),
            ], limit=1)

        def create_pos():
            cash_journal = self._journal('CSH2C') or self._journal('CSH1')
            if not cash_journal:
                raise UserError(_('Create a cash journal for %s first.', company.name))
            payment_method = env['pos.payment.method'].search([
                ('journal_id', '=', cash_journal.id),
            ], limit=1)
            if not payment_method:
                payment_method = env['pos.payment.method'].create({
                    'name': _('Cash %s', B2C),
                    'journal_id': cash_journal.id,
                    'company_id': company.id,
                })
            return env['pos.config'].create({
                'name': B2C,
                'company_id': company.id,
                'journal_id': (self._journal('POS') or self._journal('POSS')).id,
                'payment_method_ids': [(6, 0, payment_method.ids)],
            })

        reqs.append({
            'code': 'pos.config', 'name': 'نقطة بيع %s' % B2C,
            'kind': 'كاشير', 'find': find_pos, 'create': create_pos,
        })

        # ---- analytic distribution by journal --------------------------------
        for code, journal_code, analytic_name in (
                ('distribution.b2c', 'POS', B2C),
                ('distribution.b2b', 'SAL2B', B2B)):
            def find(jcode=journal_code):
                journal = self._journal(jcode)
                if not journal:
                    return env['account.analytic.distribution.model']
                return env['account.analytic.distribution.model'].search([
                    ('journal_id', '=', journal.id),
                ], limit=1)

            def create(jcode=journal_code, aname=analytic_name):
                journal = self._journal(jcode)
                account = self._analytic_account(aname)
                if not journal or not account:
                    raise UserError(_(
                        'Create the journal %(journal)s and the analytic account '
                        '%(account)s first.', journal=jcode, account=aname))
                return env['account.analytic.distribution.model'].create({
                    'journal_id': journal.id,
                    'analytic_distribution': {str(account.id): 100},
                    'company_id': company.id,
                })
            reqs.append({
                'code': code,
                'name': 'توزيع تحليلي تلقائي: %s ← %s' % (journal_code, analytic_name),
                'kind': 'توزيع تحليلي', 'find': find, 'create': create,
            })

        # ---- settings that must stay manual ---------------------------------
        company_checks = [
            ('company.name', 'اسم الشركة القانوني',
             _('Current: %s. Set the legal name exactly as on the tax card.',
               company.name)),
            ('company.vat', 'الرقم الضريبي',
             _('Current: %s. Enter the tax registration number — it goes on every '
               'B2B invoice and is required for ETA.', company.vat or '—')),
            ('company.currency', 'عملة الشركة',
             _('Current: %s. It must be EGP, and it can only be changed while the '
               'company has no accounting entries.',
               company.currency_id.name)),
            ('company.country', 'الدولة',
             _('Current: %s. Country drives the chart template (l10n_eg) and the '
               'fiscal position.', company.country_id.name or '—')),
            ('company.chart', 'دليل الحسابات',
             _('Current chart: %s. Do not reload the chart on a database that '
               'already has entries — fix what is missing with a new account '
               'instead.', company.chart_template or '—')),
        ]
        for code, name, detail in company_checks:
            reqs.append({
                'code': code, 'name': name, 'kind': 'بيانات الشركة',
                'find': lambda: True, 'create': None, 'manual': detail,
            })

        # ---- rights of the user running the wizard ---------------------------
        # The wizard itself runs as sudo (see action_audit), so it will happily
        # configure journals the caller cannot even read. Everything created
        # here therefore stays invisible to him until he is given accounting
        # access — say so instead of letting him wonder why the menu is empty.
        user = self.env.user
        has_accounting = (
            user.has_group('account.group_account_user')
            or user.has_group('account.group_account_manager'))
        if not has_accounting:
            reqs.append({
                'code': 'user.accounting',
                'name': 'صلاحيات المحاسبة للحساب الحالي',
                'kind': 'صلاحيات', 'find': lambda: False, 'create': None,
                'manual': _(
                    'User %(login)s has no accounting access. Everything created '
                    'here exists, but the journals and analytic plans stay '
                    'invisible to him: Settings ▸ Users ▸ %(login)s ▸ Accounting '
                    '→ give him access, then reload.',
                    login=user.login),
            })

        return reqs

    # ================================================================ actions
    def _write_lines(self, rows):
        self.line_ids.unlink()
        values = []
        for sequence, row in enumerate(rows):
            values.append({
                'setup_id': self.id,
                'sequence': sequence,
                'code': row['code'],
                'name': row['name'],
                'kind': row['kind'],
                'status': row['status'],
                'detail': row.get('detail', ''),
            })
        self.env['cb.alraja.setup.line'].create(values)

    def action_audit(self):
        # الإعدادات المقروءة هنا (خطط تحليلية، يوميات، نقطة بيع، مواقع مخزون)
        # محتاجة مجموعات محاسبية/مخزنية أوسع من «مدير إعدادات» — وده بالظبط
        # حساب العميل، فالأوديت كان بيقع بـ AccessError على account.analytic.plan.
        # الـACL بيقصر المعالج على base.group_system، فالتوسيع هنا مش بيفتح الباب.
        wizard = self.sudo()
        rows = []
        for requirement in wizard._requirements():
            found = requirement['find']()
            if requirement.get('manual'):
                status = 'manual'
                detail = requirement['manual']
            elif found:
                status = 'ok'
                detail = (requirement.get('note')
                          or (found.display_name if hasattr(found, 'display_name') else ''))
            else:
                status = 'missing'
                detail = _('Will be created by "Apply".')
            rows.append(dict(requirement, status=status, detail=detail))
        self.write({'audit_only': True})
        wizard._write_lines(rows)
        return self._reopen()

    def action_apply(self):
        wizard = self.sudo()          # نفس سبب action_audit
        rows = []
        for requirement in wizard._requirements():
            found = requirement['find']()
            if requirement.get('manual'):
                rows.append(dict(requirement, status='manual',
                                 detail=requirement['manual']))
                continue
            if found:
                rows.append(dict(requirement, status='ok',
                                 detail=requirement.get('note') or found.display_name))
                continue
            if requirement['create'] is None:
                rows.append(dict(requirement, status='missing'))
                continue
            try:
                created = requirement['create']()
                rows.append(dict(requirement, status='created',
                                 detail=created.display_name))
            except Exception as error:                   # noqa: BLE001
                rows.append(dict(requirement, status='warning',
                                 detail=str(error)))
        self.write({'audit_only': False})
        wizard._write_lines(rows)
        wizard._store_parameters()
        return self._reopen()

    def _store_parameters(self):
        """Hand the ids to the modules that use them."""
        params = self.env['ir.config_parameter'].sudo()
        mapping = {
            'cb_b2b_flow.analytic_b2c_id': self._analytic_account(B2C),
            'cb_b2b_flow.analytic_b2b_id': self._analytic_account(B2B),
            'cb_b2b_flow.source_location_id': self.env['stock.location'].search([
                ('usage', '=', 'internal'),
                ('company_id', '=', self.company_id.id),
                ('location_id.usage', '=', 'view'),
            ], limit=1),
            'cb_b2b_flow.dest_location_id': self._b2b_location(),
            'cb_b2b_flow.bank_b2c_journal_id': self._journal('BNK2C'),
            'cb_b2b_flow.bank_b2b_journal_id': self._journal('BNK2B'),
        }
        for key, record in mapping.items():
            if record:
                params.set_param(key, record.id)
        if not params.get_param('cb_b2b_flow.markup'):
            params.set_param('cb_b2b_flow.markup', '0')
        params.set_param('cb_b2b_flow.mode', 'one_company')

    def _reopen(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Alraja for equipment — setup'),
            'res_model': 'cb.alraja.setup',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
        }


class CbAlrajaSetupLine(models.TransientModel):
    _name = 'cb.alraja.setup.line'
    _description = 'Alraja setup checklist line'
    _order = 'sequence, id'

    setup_id = fields.Many2one('cb.alraja.setup', ondelete='cascade', required=True)
    sequence = fields.Integer()
    code = fields.Char(string='Key')
    name = fields.Char(string='Requirement')
    kind = fields.Char(string='Kind')
    status = fields.Selection(STATUS, string='Status')
    detail = fields.Text(string='Detail')
