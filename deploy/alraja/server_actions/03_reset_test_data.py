# =====================================================================
#  تصفير بيانات التجربة — بيمسح القيود والمدفوعات والشيكات وأوردرات الكاشير
#  Server Action · Model: Companies · Execute Python Code
#
#  ⚠️ ده مش «مسح الداتابيز»: قاعدة البيانات نفسها بتتمسح من لوحة الاستضافة (أو
#  /web/database/manager بكلمة سر الـmaster)، مش من جوه أودو. الأكشن ده بينضّف
#  **البيانات المحاسبية** اللي جوه الشركة، عشان تقدر تحوّل العملة بعدها.
#
#  اقرأ الأول 02_inspect_moves: لو القيود دي بيانات عميل حقيقية، متشغّلش ده.
#  وخد نسخة احتياطية (Backup) من الإعدادات قبل أي حاجة.
# =====================================================================
I_AM_SURE = False      # خليها True بعد النسخة الاحتياطية

if not I_AM_SURE:
    raise UserError('الأكشن ده بيمسح كل القيود والمدفوعات. خد نسخة احتياطية من '
                    'الإعدادات → قاعدة البيانات، وبعدين خلي I_AM_SURE = True.')

# إجراء صيانة: أودو بيرفض حذف جلسة كاشير/قيد عن طريق الأدمن العادي، والحذف
# هنا مش تصعيد صلاحيات لمستخدم — هو تنظيف بنقره زر بعد ما قال «متأكد».
env = env(su=True)

COMPANY = env['res.company'].search([], limit=1, order='id')
removed = []
kept = []


def drop_payment(payment):
    if not payment:
        return
    if payment.state == 'posted':
        payment.action_draft()
    if payment.state != 'cancel':
        payment.action_cancel()
    payment.unlink()


# ١) الشيكات والتسويات والسحبات (لو الموديولات مركّبة)
if 'cb.cheque' in env:
    for cheque in env['cb.cheque'].search([]):
        drop_payment(cheque.payment_id)
    cheques = env['cb.cheque'].search([])
    cheques.unlink()
    removed.append('شيكات: %s' % len(cheques))

if 'cb.b2b.settlement' in env:
    for settlement in env['cb.b2b.settlement'].search([]):
        drop_payment(settlement.payment_id)
    settlements = env['cb.b2b.settlement'].search([])
    settlements.unlink()
    removed.append('تسويات: %s' % len(settlements))

if 'cb.internal.advance' in env:
    advances = env['cb.internal.advance'].search([])
    advances.unlink()
    removed.append('سحبات: %s' % len(advances))

# ٢) المدفوعات
payments = env['account.payment'].search([('company_id', '=', COMPANY.id)])
for payment in payments:
    drop_payment(payment)
removed.append('مدفوعات: %s' % len(payments))

# ٣) القيود المسجّلة → مسودة. الخطوة دي **قبل** الكاشير: قيد الوردية بيبقى
#    مسوّى، وأودو بيرفض أي تعديل على أوردر قبل ما القيد يرجع مسودة.
Moves = env['account.move']
posted = Moves.search([('company_id', '=', COMPANY.id), ('state', '=', 'posted')])
if posted:
    posted.button_draft()
removed.append('قيود اترجعت مسودة: %s' % len(posted))

# ٤) الكاشير — الأوردرات لازم تبقى «ملغية» قبل الحذف
if 'pos.order' in env:
    orders = env['pos.order'].search([])
    if orders:
        orders.write({'state': 'cancel'})
        orders.payment_ids.unlink()
        orders.unlink()
    removed.append('أوردرات كاشير: %s' % len(orders))
    sessions = env['pos.session'].search([])
    if sessions:
        sessions.unlink()
    removed.append('ورديات كاشير: %s' % len(sessions))

# ٥) القيود نفسها
all_moves = Moves.search([('company_id', '=', COMPANY.id)])
removed.append('قيود وفواتير: %s' % len(all_moves))
all_moves.unlink()

# ٦) حركات المخزون المفتوحة (المنتهية أودو بيرفض حذفها)
Picking = env['stock.picking']
pending = Picking.search([('company_id', '=', COMPANY.id), ('state', '!=', 'done')])
if pending:
    pending.move_ids._action_cancel()
    pending.unlink()
    removed.append('حركات مخزون مفتوحة: %s' % len(pending))

done = Picking.search_count([('company_id', '=', COMPANY.id), ('state', '=', 'done')])
if done:
    kept.append('%s حركة مخزون منتهية (أودو بيحتفظ بيها — ومفيش لها أثر محاسبي '
                'في التقييم اليدوي)' % done)

# ٧) النتيجة
posted_left = Moves.search_count([('company_id', '=', COMPANY.id),
                                  ('state', '=', 'posted')])
message = '<b>اتمسح:</b><br/>%s' % ('<br/>'.join(removed) or 'ولا حاجة')
if kept:
    message += '<br/><br/><b>فضل:</b><br/>%s' % '<br/>'.join(kept)
message += '<br/><br/><b>قيود مسجّلة متبقية:</b> %s' % posted_left
if not posted_left:
    message += ('<br/>تمام — شغّل أكشن العملة (01) دلوقتي وهتتحول من غير أي تحذير.')

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — تصفير بيانات التجربة',
        'message': message,
        'type': 'warning',
        'sticky': True,
    },
}
