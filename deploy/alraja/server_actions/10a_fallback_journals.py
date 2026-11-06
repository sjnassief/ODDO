# =====================================================================
#  بديل مؤقت لليوميات — لو موديول cb_alraja_setup مش مركّب
#  Server Action · Model: Companies · Execute Python Code
#
#  بيعمل بـOdoo القياسي اللي المعالج بيعمله:
#    ٨ يوميات (CSH2C/CSH2B/BNK2C/BNK2B/SAL2B/POS/CHQIN/CHQOU)
#    + خطة تحليل ومركزي تكلفة (الرجاء B2C / الرجاء B2B)
#    + رف «التوريدات» في المخزن
#
#  اللي **مش** ممكن يستعمله: التوزيع التحليلي التلقائي على فاتورة B2B، لأنه
#  كود في الموديول مش إعداد. شيكات cb_cheques ودورة cb_b2b_flow كمان محتاجين
#  الموديولات نفسها.
# =====================================================================
# تهيئة إعدادات: الأدمن العادي عند أودو مش مسموح له يقرأ الخطط التحليلية ولا
# ينشئ يوميات، والمعالج الأصلي (cb.alraja.setup) شغّال بنفس الأسلوب.
env = env(su=True)

COMPANY = env['res.company'].search([], limit=1, order='id')
lines = []

# ١) خطة التحليل + مركزي التكلفة
plan = env['account.analytic.plan'].search([('name', '=', 'النشاطات')], limit=1)
if not plan:
    plan = env['account.analytic.plan'].create({'name': 'النشاطات'})
    lines.append('خطة تحليل «النشاطات»: اتعملت')
for account_name in ['الرجاء B2C', 'الرجاء B2B']:
    found = env['account.analytic.account'].search([('name', '=', account_name)], limit=1)
    if not found:
        env['account.analytic.account'].create({'name': account_name, 'plan_id': plan.id})
        lines.append('مركز تكلفة «%s»: اتعمل' % account_name)

# ٢) اليوميات الثمانية — الأكواد ٥ حروف (أودو بيقص أي كود أطول بصمت)
JOURNALS = [
    ('CSH2C', 'خزنة الرجاء B2C', 'cash'),
    ('CSH2B', 'خزنة الرجاء B2B', 'cash'),
    ('BNK2C', 'بنك الرجاء B2C', 'bank'),
    ('BNK2B', 'بنك الرجاء B2B', 'bank'),
    ('SAL2B', 'مبيعات B2B', 'sale'),
    ('POS', 'كاشير الرجاء B2C', 'sale'),
    ('CHQIN', 'شيكات واردة', 'bank'),
    ('CHQOU', 'شيكات صادرة', 'bank'),
]
made, existing = 0, 0
for code, name, kind in JOURNALS:
    found = env['account.journal'].search([('code', '=', code),
                                           ('company_id', '=', COMPANY.id)], limit=1)
    if found:
        existing += 1
        continue
    values = {'name': name, 'code': code, 'type': kind, 'company_id': COMPANY.id}
    try:
        env['account.journal'].create(values)
        made += 1
    except Exception:
        # الكود محجوز في يومية تانية — منلمسش حاجة، بنقول بس
        lines.append('كود %s محجوز ليومية تانية — سيبته' % code)
lines.append('يوميات جديدة: %s — موجودة قبل كده: %s' % (made, existing))

# ٣) رف التوريدات (بيستخدمه B2B)
warehouse = env['stock.warehouse'].search([('company_id', '=', COMPANY.id)], limit=1)
shelf = env['stock.location'].search([('name', '=', 'التوريدات'),
                                      ('usage', '=', 'internal')], limit=1)
if not shelf and warehouse:
    env['stock.location'].create({
        'name': 'التوريدات',
        'location_id': warehouse.lot_stock_id.id,
        'usage': 'internal',
        'company_id': COMPANY.id,
    })
    lines.append('رف «التوريدات»: اتعمل')
elif shelf:
    lines.append('رف «التوريدات»: موجود')

# ٤) كاشير — لو مفيش ولا واحد
configs = env['pos.config'].search_count([('company_id', '=', COMPANY.id)])
lines.append('كاشيرات متعرّفة: %s' % configs)
if not configs:
    lines.append('مفيش كاشير — اعمله من نقطة البيع → الإعدادات → نقطة بيع جديدة')

# ٥) اللي محتاج الموديولات
missing_modules = []
if 'cb.cheque' not in env:
    missing_modules.append('cb_cheques (الشيكات)')
if 'cb.internal.advance' not in env:
    missing_modules.append('cb_b2b_flow (السحبة والتسوية)')
if missing_modules:
    lines.append('محتاج تركيب: %s' % ' · '.join(missing_modules))

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — اليوميات (بديل مؤقت)',
        'message': '<br/>'.join(lines),
        'type': 'success',
        'sticky': True,
    },
}
