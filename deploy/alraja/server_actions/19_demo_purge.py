# =====================================================================
#  مسح الديمو — بيشيل اللي أودو بيسمح بحذفه، وبيقوله بصراحة اللي هيفضل
#  Server Action · Model: Partners · Execute Python Code
#
#  قاعدة مهمة: الأكشن ده **مايجرّبش** حذف حاجة أودو هيرفضها. لو جرّب، قاعدة
#  البيانات هتلغي الترنزاكشن كله (مفيش savepoint في Server Action) والعميل
#  هيشوف خطأ بدل تقرير. عشان كده بنختبر الأول، وبعدين نمسح.
# =====================================================================
MARK = 'ALRAJA-DEMO'
removed = []
kept = []

params = env['ir.config_parameter'].sudo()
move_start = int(params.get_param('alraja.demo.move_start') or 0)
picking_start = int(params.get_param('alraja.demo.picking_start') or 0)

partners = env['res.partner'].search([('ref', '=', MARK)])
products = env['product.product'].search([('default_code', '=like', 'DM-%')])


def drop_payment(payment):
    # قيد الدفعة مسوّى مع الفاتورة، فأودو بيرفض الحذف قبل الإلغاء
    if not payment:
        return
    if payment.state == 'posted':
        payment.action_draft()
    if payment.state != 'cancel':
        payment.action_cancel()
    payment.unlink()


def drop(label, records):
    if not records:
        return
    records.unlink()
    removed.append('%s: %s' % (label, len(records)))


# ١) أوردرات الكاشير — الدفعة الأول لأن pos.payment بيمسك في الأوردر.
#    وردية مقفولة = أوردراتها مربوطة بقيد الوردية، وأودو بيرفض أي تعديل عليها،
#    فبنسيبها ونقول كده بدل ما الترنزاكشن كله يقع.
orders = env['pos.order'].search(['|', ('name', '=like', 'DEMO-POS-%'),
                                  ('pos_reference', '=like', 'DEMO-%')])
open_orders = orders.filtered(lambda o: o.session_id.state != 'closed')
closed_orders = orders - open_orders
if open_orders:
    open_orders.payment_ids.unlink()
    open_orders.write({'state': 'cancel'})
    drop('أوردرات كاشير', open_orders)
if closed_orders:
    kept.append('%s أوردر كاشير — الوردية %s مقفولة (قيدها مسجّل)'
                % (len(closed_orders), closed_orders[0].session_id.name))

# ٢) الشيكات والتسويات والسحبات
if 'cb.cheque' in env:
    cheques = env['cb.cheque'].search([('name', '=like', 'DM-%')])
    for cheque in cheques:
        drop_payment(cheque.payment_id)
    drop('شيكات', cheques)

if 'cb.b2b.settlement' in env:
    settlements = env['cb.b2b.settlement'].search([('name', '=like', 'DM-%')])
    for settlement in settlements:
        drop_payment(settlement.payment_id)
    drop('تسويات B2B', settlements)

if 'cb.internal.advance' in env:
    advances = env['cb.internal.advance'].search([('name', '=like', 'DM-B2B-%')])
    drop('سحبات B2B', advances)

# ٣) مدفوعات أطراف الديمو
if partners:
    payments = env['account.payment'].search([('partner_id', 'in', partners.ids)])
    if payments:
        posted = payments.filtered(lambda p: p.state == 'posted')
        if posted:
            posted.action_cancel()
        drop('مدفوعات', payments)

# ٤) القيود اللي الديمو عملها (بالعلامة أو بالعلامة العالية)
Moves = env['account.move']
if partners:
    moves = Moves.search(['&', ('id', '>', move_start),
                          '|', ('ref', '=', MARK), ('partner_id', 'in', partners.ids)])
else:
    moves = Moves.search([('ref', '=', MARK)])
posted_moves = moves.filtered(lambda m: m.state == 'posted')
if posted_moves:
    posted_moves.button_draft()
drop('قيود وفواتير', moves)

# ٥) الحركات اللي لسه مش منفّذة
Picking = env['stock.picking']
pending = Picking.search(['&', ('id', '>', picking_start), ('state', '!=', 'done')])
if pending:
    pending.move_ids._action_cancel()
drop('حركات مخزون', pending)

# ٦) الأصناف والأطراف — بس لو مفيش حاجة بتمسك فيهم
if products:
    done_moves = env['stock.move'].search_count([('product_id', 'in', products.ids),
                                                 ('state', '=', 'done')])
    if done_moves:
        kept.append('%s صنف — ليهم %s حركة مخزون منتهية (أودو بيرفض حذفها)'
                    % (len(products), done_moves))
    else:
        products.unlink()
        removed.append('أصناف: %s' % len(products))

if partners:
    linked = Moves.search_count([('partner_id', 'in', partners.ids)]) + \
        env['account.payment'].search_count([('partner_id', 'in', partners.ids)])
    if linked:
        kept.append('%s طرف — ليهم %s مستند لسه موجود' % (len(partners), linked))
    else:
        env['account.payment.register'].sudo().search([]).unlink()
        partners.unlink()
        removed.append('أطراف: %s' % len(partners))

message = '<b>اتمسح (%s):</b><br/>%s' % (len(removed), '<br/>'.join(removed) or 'ولا حاجة')
if kept:
    message += ('<br/><br/><b>فضل (%s):</b><br/>%s'
                '<br/><br/>الفضلات دي هي أثر الدورة على المخزون — '
                'لو الأصناف مش عايزها: اعمل إرجاع للاستلام أو أرشف الأصناف.'
                % (len(kept), '<br/>'.join(kept)))

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — مسح الديمو',
        'message': message,
        'type': 'warning',
        'sticky': True,
    },
}
