# =====================================================================
#  الرجاء للمعدات — مين B2B ومين B2C؟ (تقرير فوري)
#  Server Action · Model: Partners · Execute Python Code · قراءة فقط
# =====================================================================
COMPANY = env['res.company'].search([], limit=1, order='id')
CURRENCY = COMPANY.currency_id.name
TODAY = datetime.date.today()
START = TODAY.replace(day=1, month=1)
B2C_JOURNALS = ['CSH2C', 'BNK2C', 'POS']
B2B_JOURNALS = ['CSH2B', 'BNK2B', 'SAL2B']
lines = []

Analytic = env['account.analytic.account'].sudo()
b2c = Analytic.search([('name', '=', 'الرجاء B2C')], limit=1)
b2b = Analytic.search([('name', '=', 'الرجاء B2B')], limit=1)
if not b2c or not b2b:
    raise UserError('مراكز التكلفة مش موجودة — شغّل 24_activity_split أول.')
lines.append('<b>التمييز الأساسي</b>: مركز التكلفة — %s مقابل %s' % (b2c.name, b2b.name))

MoveLine = env['account.move.line'].sudo()
for label, account in (('B2C', b2c), ('B2B', b2b)):
    candidate = MoveLine.search([
        ('parent_state', '=', 'posted'),
        ('date', '>=', START),
        ('analytic_distribution', '!=', False),
        ('tax_line_id', '=', False),
        ('account_id.account_type', 'in', ('income', 'income_other')),
    ])
    revenue = 0.0
    count = 0
    for line in candidate:
        share = line.analytic_distribution.get(str(account.id))
        if not share:
            continue
        revenue += -line.balance * share / 100.0
        count += 1
    lines.append('<b>%s</b> — %s · %s سطر إيراد · إجمالي %s %s' % (
        label, account.name, count, round(revenue, 2), CURRENCY))

Journal = env['account.journal'].sudo()
for label, codes in (('B2C', B2C_JOURNALS), ('B2B', B2B_JOURNALS)):
    journals = Journal.search([('code', 'in', codes)])
    if not journals:
        lines.append('<b>%s</b>: اليوميات مش موجودة (%s)' % (label, ', '.join(codes)))
        continue
    moves = env['account.move'].sudo().search_count([
        ('journal_id', 'in', journals.ids), ('state', '=', 'posted'),
        ('date', '>=', START)])
    lines.append('<b>%s</b> — اليوميات: %s · مستندات مرحّلة: %s' % (
        label, ', '.join(journals.mapped('code')), moves))

shelf = env['stock.location'].sudo().search([('name', '=', 'التوريدات')], limit=1)
if shelf:
    quants = env['stock.quant'].sudo().search([('location_id', '=', shelf.id)])
    lines.append('<b>رف B2B</b> %s — %s أصناف · %s وحدة' % (
        shelf.complete_name, len(quants),
        round(sum(quants.mapped('quantity')), 2)))
else:
    lines.append('<b>رف B2B</b>: موقع «التوريدات» مش موجود')

if 'cb.internal.advance' in env:
    Advance = env['cb.internal.advance'].sudo()
    opened = Advance.search([('state', '=', 'pulled')])
    lines.append('<b>سحبات B2B مفتوحة</b>: %s مستند · %s %s' % (
        len(opened), round(sum(opened.mapped('amount_open')), 2), CURRENCY))
if 'cb.b2b.settlement' in env:
    settled = env['cb.b2b.settlement'].sudo().search([('state', '=', 'posted')])
    lines.append('<b>تسويات B2B مرحّلة</b>: %s مستند · %s %s' % (
        len(settled), round(sum(settled.mapped('amount_total')), 2), CURRENCY))

lines.append('<b>الخلاصة</b>: عميل التجزئة = POS/فاتورة B2C · عميل التوريدات = '
             'سحب من رف B2B + تسوية على BNK2B')

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — الفرق بين B2B و B2C (من %s)' % START,
        'message': '<br/>'.join(lines),
        'type': 'info',
        'sticky': True,
    },
}
