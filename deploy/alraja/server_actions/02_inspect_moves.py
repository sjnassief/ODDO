# =====================================================================
#  تقرير: إيه القيود المسجّلة اللي في الشركة؟ (قراءة بس — ما بيكتبش حاجة)
#  Server Action · Model: Companies · Execute Python Code
#
#  شغّله قبل أي قرار: لو القيود دي بيانات عميل حقيقية ممنوع تلمسها، ولو دي
#  تجارب/ديمو فالسكريبت اللي بعده بينضّفها.
# =====================================================================
COMPANY = env['res.company'].search([], limit=1, order='id')

Moves = env['account.move']
posted = Moves.search([('company_id', '=', COMPANY.id), ('state', '=', 'posted')])
drafts = Moves.search_count([('company_id', '=', COMPANY.id), ('state', '=', 'draft')])

payments = env['account.payment'].search_count([('company_id', '=', COMPANY.id)])
pickings_done = env['stock.picking'].search_count([('state', '=', 'done'),
                                                   ('company_id', '=', COMPANY.id)])
pos_orders = env['pos.order'].search_count([('company_id', '=', COMPANY.id)])
partners = env['res.partner'].search_count([('parent_id', '=', False)])

rows = []
for move in posted:
    rows.append('%s · %s · %s · %s %s' % (
        move.name,
        str(move.date),
        move.partner_id.name or '—',
        round(move.amount_total, 2),
        move.currency_id.name))
    if len(rows) >= 40:
        rows.append('…')
        break

message = (
    '<b>العملة الحالية:</b> %s<br/>'
    '<b>قيود مسجّلة:</b> %s · <b>مسودات:</b> %s<br/>'
    '<b>مدفوعات:</b> %s · <b>حركات مخزون منتهية:</b> %s · <b>أوردرات كاشير:</b> %s<br/>'
    '<b>أطراف:</b> %s'
    % (COMPANY.currency_id.name, len(posted), drafts, payments, pickings_done,
       pos_orders, partners))
if rows:
    message += '<br/><br/><b>القيود:</b><br/>' + '<br/>'.join(rows)
if not posted:
    message += '<br/><br/>مفيش قيود مسجّلة — تحويل العملة آمن من دلوقتي.'

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — فحص القيود',
        'message': message,
        'type': 'info',
        'sticky': True,
    },
}
