# =====================================================================
#  الرجاء للمعدات — تفريق «الشركتين» (النشاطين) جوه المحاسبة
#  بينشئ: خطة التحليل + مركز تكلفة B2C/B2B + حسابات إيراد منفصلة
#          + اليوميات الستة + قواعد التوزيع حسب اليومية
#          + يرجع يوسم/يعيد تصنيف القيود القديمة
#  Server Action · Model: Partners · Execute Python Code · آمن للتكرار
# =====================================================================
COMPANY = env['res.company'].search([], limit=1, order='id')
PLAN_NAME = 'النشاطات'
B2C_NAME = 'الرجاء B2C'
B2B_NAME = 'الرجاء B2B'
INCOME_B2C = 'إيراد B2C'
INCOME_B2B = 'إيراد B2B'
JOURNALS = [
    ('CSH2C', 'خزنة الرجاء B2C', 'cash', 'b2c'),
    ('CSH2B', 'خزنة الرجاء B2B', 'cash', 'b2b'),
    ('BNK2C', 'بنك الرجاء B2C', 'bank', 'b2c'),
    ('BNK2B', 'بنك الرجاء B2B', 'bank', 'b2b'),
    ('SAL2B', 'مبيعات B2B', 'sale', 'b2b'),
    ('POS', 'كاشير الرجاء B2C', 'sale', 'b2c'),
]
lines = []

# ── ١) خطة التحليل ───────────────────────────────────────────────────
Plan = env['account.analytic.plan'].sudo()
plan = Plan.search([('name', '=', PLAN_NAME)], limit=1)
if not plan:
    existing_plans = Plan.search([])
    plan = existing_plans if len(existing_plans) == 1 else Plan.create(
        {'name': PLAN_NAME})
lines.append('خطة التحليل: %s' % plan.name)

# ── ٢) مركز التكلفة لكل نشاط ────────────────────────────────────────
Analytic = env['account.analytic.account'].sudo()
accounts = {}
for key, name in (('b2c', B2C_NAME), ('b2b', B2B_NAME)):
    account = Analytic.search([('name', '=', name)], limit=1)
    if not account:
        account = Analytic.create({
            'name': name, 'plan_id': plan.id, 'company_id': COMPANY.id})
    accounts[key] = account
    lines.append('مركز تكلفة %s: %s' % (name, account.name))

# ── ٣) حساب إيراد منفصل لكل نشاط في دليل الحسابات ───────────────────
Account = env['account.account'].sudo()
income_accounts = {}
for key, name, prefix in (('b2c', INCOME_B2C, '4'), ('b2b', INCOME_B2B, '4')):
    account = Account.search([('name', '=', name)], limit=1)
    if not account:
        used = [int(row.code) for row in Account.search([('code', '=like', '4%')])
                if (row.code or '').isdigit()]
        code = str((max(used) + 1) if used else 4100)
        account = Account.create({
            'name': name,
            'code': code,
            'account_type': 'income',
            'company_id': COMPANY.id,
        })
    income_accounts[key] = account
    lines.append('حساب إيراد %s: %s %s' % (name, account.code, account.name))

# ── ٤) اليوميات + ربط الإعدادات + الحساب الافتراضي ───────────────────
Journal = env['account.journal'].sudo()
journals = {}
for code, name, journal_type, activity in JOURNALS:
    journal = Journal.search(
        [('code', '=', code), ('company_id', '=', COMPANY.id)], limit=1)
    if not journal:
        journal = Journal.create({
            'name': name, 'code': code, 'type': journal_type,
            'company_id': COMPANY.id,
        })
    if journal_type == 'sale':
        wanted = income_accounts[activity]
        if 'default_account_id' in journal._fields \
                and journal.default_account_id != wanted:
            journal.write({'default_account_id': wanted.id})
    journals[code] = journal
lines.append('اليوميات: %s' % ', '.join(
    '%s=%s' % (code, journals[code].name) for code, _, _, _ in JOURNALS))

params = env['ir.config_parameter'].sudo()
params.set_param('cb_b2b_flow.analytic_b2c_id', accounts['b2c'].id)
params.set_param('cb_b2b_flow.analytic_b2b_id', accounts['b2b'].id)
params.set_param('cb_b2b_flow.bank_b2c_journal_id', journals['BNK2C'].id)
params.set_param('cb_b2b_flow.bank_b2b_journal_id', journals['BNK2B'].id)
params.set_param('cb_alraja_setup.income_b2c_account_id', income_accounts['b2c'].id)
params.set_param('cb_alraja_setup.income_b2b_account_id', income_accounts['b2b'].id)

# ── ٥) قاعدة توزيع لكل يومية (ده اللي بيفرّق أوتوماتيك) ─────────────
Model = env['account.analytic.distribution.model'].sudo()
created_models = 0
for code, name, journal_type, activity in JOURNALS:
    journal = journals[code]
    distribution = {str(accounts[activity].id): 100.0}
    existing = Model.search([('journal_id', '=', journal.id)], limit=1)
    if existing:
        if existing.analytic_distribution != distribution:
            existing.write({'analytic_distribution': distribution})
    else:
        Model.create({
            'journal_id': journal.id,
            'company_id': COMPANY.id,
            'analytic_distribution': distribution,
        })
        created_models += 1
lines.append('قواعد التوزيع حسب اليومية: %s جديدة · إجمالي %s' % (
    created_models, Model.search_count([('journal_id', '!=', False)])))

# ── ٦) وسم القيود القديمة + نقل الإيراد لحساب النشاط ────────────────
MoveLine = env['account.move.line'].sudo()
tagged = 0
recoded = 0
for code, name, journal_type, activity in JOURNALS:
    journal = journals[code]
    distribution = {str(accounts[activity].id): 100.0}
    pending = MoveLine.search([
        ('journal_id', '=', journal.id),
        ('parent_state', '=', 'posted'),
        ('analytic_distribution', '=', False),
        ('display_type', 'not in', ('line_section', 'line_note')),
        ('account_id.account_type', 'not in',
         ('asset_receivable', 'liability_payable')),
    ], limit=500)
    if pending:
        pending.write({'analytic_distribution': distribution})
        tagged += len(pending)

    if journal_type == 'sale':
        # سطور الإيراد بس، وعلى فواتير العملاء — مش قيود تقفيل الكاشير.
        revenue = MoveLine.search([
            ('journal_id', '=', journal.id),
            ('parent_state', '=', 'posted'),
            ('move_id.move_type', 'in', ('out_invoice', 'out_refund')),
            ('display_type', '=', 'product'),
            ('tax_line_id', '=', False),
            ('account_id.account_type', 'in', ('income', 'income_other')),
            ('account_id', '!=', income_accounts[activity].id),
        ], limit=500)
        if revenue:
            try:
                revenue.write({'account_id': income_accounts[activity].id})
                recoded += len(revenue)
            except UserError:
                lines.append('سطور إيراد في %s مقفولة — ما اتنقلتش' % code)
lines.append('قيود قديمة اتوسمت: %s سطر · سطور إيراد اتنقلت لحساب النشاط: %s' % (
    tagged, recoded))

# ── ٧) التأكيد ──────────────────────────────────────────────────────
lines.append('النتيجة: %s = %s (إيراد %s) · %s = %s (إيراد %s)' % (
    B2C_NAME, ', '.join(c for c, _, _, a in JOURNALS if a == 'b2c'),
    income_accounts['b2c'].code,
    B2B_NAME, ', '.join(c for c, _, _, a in JOURNALS if a == 'b2b'),
    income_accounts['b2b'].code))
lines.append('من دلوقتي: أي فاتورة على POS/BNK2C/CSH2C بتتحسب B2C، '
             'وأي واحدة على SAL2B/BNK2B/CSH2B بتتحسب B2B — مركز تكلفة وحساب إيراد، '
             'من غير أي اختيار يدوي.')

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — تفريق النشاطين جوه المحاسبة',
        'message': '<br/>'.join(lines),
        'type': 'success',
        'sticky': True,
    },
}
