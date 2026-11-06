# =====================================================================
#  الرجاء للمعدات — الديمو (٥ من ٦): شيك صادر محصّل + وارد مستحق + وارد مرتجع
#  Server Action · Model: Partners · Execute Python Code
# =====================================================================
MARK = 'ALRAJA-DEMO'
COMPANY = env['res.company'].search([], limit=1, order='id')
TODAY = datetime.date.today()
lines = []

if 'cb.cheque' not in env:
    raise UserError('موديول cb_cheques مش مركّب — الأكشن ده محتاجه.')

Journal = env['account.journal']
journal = lambda code: Journal.search([('code', '=', code),                      # noqa: E731
                                       ('company_id', '=', COMPANY.id)], limit=1)
Cheque = env['cb.cheque']

supplier = env['res.partner'].search([('name', '=', 'الحرية للتوريدات الصناعية')], limit=1)
customer = env['res.partner'].search([('name', '=', 'مؤسسة الأمل للمقاولات')], limit=1)
if not supplier or not customer:
    raise UserError('الأطراف مش موجودين — شغّل الأكشن ١ الأول.')

# ١) شيك صادر للمورد — اتسجّل واتحصّل
if Cheque.search([('name', '=', 'DM-OUT-1001')], limit=1):
    lines.append('الشيك الصادر موجود من قبل')
else:
    outgoing = Cheque.create({
        'name': 'DM-OUT-1001',
        'direction': 'out',
        'partner_id': supplier.id,
        'amount': 7500.0,
        'issue_date': TODAY - datetime.timedelta(days=5),
        'due_date': TODAY,
        'journal_id': journal('CHQOU').id,
        'bank_name': 'البنك الأهلي المصري',
    })
    outgoing.action_register()
    outgoing.action_collect()
    lines.append('شيك صادر %s — %s %s (%s)' % (outgoing.name, outgoing.amount,
                                               COMPANY.currency_id.name, outgoing.state))

# ٢) شيك وارد من عميل — لسه مستحق
if Cheque.search([('name', '=', 'DM-IN-2001')], limit=1):
    lines.append('الشيك الوارد المستحق موجود من قبل')
else:
    incoming = Cheque.create({
        'name': 'DM-IN-2001',
        'direction': 'in',
        'partner_id': customer.id,
        'amount': 12500.0,
        'issue_date': TODAY - datetime.timedelta(days=2),
        'due_date': TODAY + datetime.timedelta(days=9),
        'journal_id': journal('CHQIN').id,
        'bank_name': 'بنك مصر',
    })
    incoming.action_register()
    lines.append('شيك وارد %s — %s %s (%s)' % (incoming.name, incoming.amount,
                                               COMPANY.currency_id.name, incoming.state))

# ٣) شيك وارد اترفض بسبب رصيد
if Cheque.search([('name', '=', 'DM-IN-2002')], limit=1):
    lines.append('الشيك المرتجع موجود من قبل')
else:
    bounced = Cheque.create({
        'name': 'DM-IN-2002',
        'direction': 'in',
        'partner_id': customer.id,
        'amount': 4300.0,
        'issue_date': TODAY - datetime.timedelta(days=30),
        'due_date': TODAY - datetime.timedelta(days=4),
        'journal_id': journal('CHQIN').id,
        'bank_name': 'بنك القاهرة',
        'return_reason': 'رصيد غير كافٍ',
    })
    bounced.action_register()
    bounced.action_collect()
    bounced.action_return()
    lines.append('شيك وارد %s — %s %s (%s)' % (bounced.name, bounced.amount,
                                               COMPANY.currency_id.name, bounced.state))

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — ديمو ٥/٦',
        'message': '<br/>'.join(lines),
        'type': 'success',
        'sticky': True,
    },
}
