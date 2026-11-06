# =====================================================================
#  الرجاء للمعدات — الديمو (٩ من ١٠): دورة المشتريات كاملة
#  RFQ (طلب عرض سعر) → أمر شراء → استلام → فاتورة مورد → دفعة
#  Server Action · Model: Partners · Execute Python Code
#  بيشتغل سواء purchase_stock مركّب أو لأ
# =====================================================================
COMPANY = env['res.company'].search([], limit=1, order='id')
TODAY = datetime.date.today()
MARK = 'ALRAJA-DEMO-BUY'
TERM_NAME = '٣٠ يوم'
lines = []

Purchase = env['purchase.order'].with_context(cb_skip_stock_guard=True)
HAS_STOCK = 'picking_ids' in env['purchase.order']._fields
if not HAS_STOCK:
    lines.append('<b>تنبيه</b>: ربط المشتريات بالمخزن (purchase_stock) مش مركّب '
                 'على السيرفر — خطوة الاستلام هتتخطى. ركّبه من التطبيقات.')

Term = env['account.payment.term']
term = Term.search([('name', '=', TERM_NAME)], limit=1)
if not term:
    term = Term.create({'name': TERM_NAME, 'line_ids': [
        (0, 0, {'value': 'percent', 'value_amount': 100.0, 'nb_days': 30})]})

vendor = env['res.partner'].search([('name', '=', 'الحرية للتوريدات الصناعية')], limit=1)
if not vendor:
    raise UserError('المورد مش موجود — شغّل 10_demo_1_assets.')

product_a = env['product.product'].search([('default_code', '=', 'DM-002')], limit=1)
product_b = env['product.product'].search([('default_code', '=', 'DM-003')], limit=1)
if not product_a or not product_b:
    raise UserError('أصناف الديمو مش موجودة — شغّل 10_demo_1_assets.')


def make_order(ref, product, qty, price):
    order = Purchase.search([('partner_ref', '=', ref)], limit=1)
    if order:
        return order, False
    order = Purchase.create({
        'partner_id': vendor.id,
        'partner_ref': ref,
        'payment_term_id': term.id,
        'order_line': [(0, 0, {
            'product_id': product.id,
            'product_qty': qty,
            'price_unit': price,
            'date_planned': TODAY + datetime.timedelta(days=7),
            'taxes_id': [(6, 0, product.supplier_taxes_id.ids)],
        })],
    })
    return order, True


def receive(picking):
    for move in picking.move_ids:
        vals = {}
        if 'quantity' in move._fields:
            vals['quantity'] = move.product_uom_qty
        if 'quantity_done' in move._fields:
            vals['quantity_done'] = move.product_uom_qty
        if 'picked' in move._fields:
            vals['picked'] = True
        move.write(vals)
    picking.with_context(cb_skip_stock_guard=True).button_validate()


# ١) طلب عرض سعر مفتوح (اللي بيتبعت للمورد ونستقبل عروضه)
rfq, created = make_order(MARK + '-RFQ1', product_a, 5, 1800.0)
lines.append('طلب عرض سعر %s — %s %s — الحالة: %s%s' % (
    rfq.name, round(rfq.amount_total, 2), COMPANY.currency_id.name, rfq.state,
    '' if created else ' (موجود من قبل)'))

# ٢) دورة كاملة: أمر شراء → استلام → فاتورة مورد → دفع
po, created = make_order(MARK + '-PO1', product_b, 4, 2300.0)
if created:
    po.button_confirm()
lines.append('أمر شراء %s — الحالة: %s' % (po.name, po.state))

if HAS_STOCK:
    picking = po.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
    if picking:
        receive(picking)
        lines.append('استلام %s — الحالة: %s' % (picking.name, picking.state))
    else:
        lines.append('الاستلام خلص قبل كده: %s' % (
            ', '.join(po.picking_ids.mapped('name')) or '—'))

bill = po.invoice_ids.filtered(lambda m: m.state == 'posted')
if not bill:
    bill = env['account.move'].search([
        ('move_type', '=', 'in_invoice'), ('state', '=', 'posted'),
        ('invoice_origin', '=', po.name)], limit=1)
if not bill:
    try:
        po.action_create_invoice()
        bill = po.invoice_ids
    except UserError:
        bill = env['account.move']   # مفيش purchase_stock: نعمل الفاتورة بإيدينا
    if bill:
        bill.write({'invoice_date': TODAY})
        bill.action_post()
if not bill:
    tax = product_b.supplier_taxes_id
    bill = env['account.move'].create({
        'move_type': 'in_invoice',
        'partner_id': vendor.id,
        'invoice_date': TODAY,
        'invoice_date_due': TODAY + datetime.timedelta(days=30),
        'invoice_origin': po.name,
        'ref': po.partner_ref,
        'invoice_line_ids': [(0, 0, {
            'product_id': product_b.id,
            'quantity': 4,
            'price_unit': 2300.0,
            'tax_ids': [(6, 0, tax.ids)],
        })],
    })
    bill.action_post()
if bill:
    lines.append('فاتورة المورد %s — %s %s — مستحق %s (%s)' % (
        bill.name, round(bill.amount_total, 2), COMPANY.currency_id.name,
        bill.invoice_date_due, bill.payment_state))

if bill and bill.payment_state != 'paid':
    journal = env['account.journal'].search(
        [('company_id', '=', COMPANY.id), ('type', 'in', ('bank', 'cash'))], limit=1)
    if not journal:
        lines.append('مفيش يومية بنك/نقدية — الدفع اتخطى.')
    else:
        register = env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids).create({
                'payment_date': TODAY,
                'amount': bill.amount_residual,
                'journal_id': journal.id,
            })
        register.sudo().action_create_payments()
        bill.invalidate_recordset()
        lines.append('الدفع اتعمل — فاتورة المورد بقت: %s' % bill.payment_state)

lines.append('ملخص: RFQ مفتوح %s · أمر شراء %s · استلام %s · فاتورة %s' % (
    rfq.name, po.state,
    ('تم' if po.picking_ids else '—') if HAS_STOCK else 'مش متاح',
    bill.name if bill else '—'))

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — ديمو ٩/١٠: دورة المشتريات',
        'message': '<br/>'.join(lines),
        'type': 'success',
        'sticky': True,
    },
}
