# =====================================================================
#  عملة الشركة = الجنيه المصري
#  Server Action · Model: Companies (res.company) · Execute Python Code
#
#  بيرفض التحويل لو فيه قيد مسجّل، لأن أودو بيخزّن المبالغ بعملة الشركة:
#  تغيير العملة بعد القيود = إعادة تسمية أرقام (١٠٠ دولار تبقى ١٠٠ جنيه).
#  لو متأكد إن الأرقام بالجنيه والتسمية بس غلط: خلي CONFIRM = True.
# =====================================================================
CONFIRM = False

COMPANY = env['res.company'].search([], limit=1, order='id')
currency = env['res.currency'].with_context(active_test=False).search(
    [('name', '=', 'EGP')], limit=1)
if not currency:
    raise UserError('عملة EGP مش موجودة في الداتابيز.')

moves = env['account.move'].search_count([('company_id', '=', COMPANY.id)])
posted = env['account.move'].search_count([('company_id', '=', COMPANY.id),
                                           ('state', '=', 'posted')])

if COMPANY.currency_id == currency:
    action = {
        'type': 'ir.actions.client',
        'tag': 'display_notification',
        'params': {'title': 'الرجاء — العملة',
                   'message': 'العملة جنيه مصري بالفعل — مفيش حاجة اتعملت.',
                   'type': 'info', 'sticky': True},
    }
elif posted and not CONFIRM:
    raise UserError(
        'الشركة فيها %s قيد مسجّل، فتحويل العملة هنا بيعيد تسمية الأرقام مش بيحوّلها.\n'
        'لو الداتابيز لسه جديدة: امسحها وأعد إنشاءها بالجنيه.\n'
        'ولو الأرقام كلها بالجنيه والتسمية بس غلط: خلي CONFIRM = True في الكود.'
        % posted)
else:
    COMPANY.write({'currency_id': currency.id})
    if not COMPANY.country_id:
        egypt = env.ref('base.eg', raise_if_not_found=False)
        if egypt:
            COMPANY.partner_id.write({'country_id': egypt.id})
    action = {
        'type': 'ir.actions.client',
        'tag': 'display_notification',
        'params': {
            'title': 'الرجاء — العملة',
            'message': ('العملة بقت <b>%s</b><br/>حركات محاسبية: %s (منها %s مسجّلة)'
                        '<br/>دليل الحسابات زي ما هو: %s'
                        % (currency.name, moves, posted, COMPANY.chart_template or '—')),
            'type': 'success',
            'sticky': True,
        },
    }
