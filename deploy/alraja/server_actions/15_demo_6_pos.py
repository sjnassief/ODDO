# =====================================================================
#  الرجاء للمعدات — الديمو (٦ من ٦): وردية كاشير + ٣ أوردرات + تقفيل
#  Server Action · Model: Partners · Execute Python Code
#  ملاحظة: ده أطول أكشن — لو الاتصال قطع، بص في «نقطة البيع» الأول قبل ما تعيده.
# =====================================================================
MARK = 'ALRAJA-DEMO'
COMPANY = env['res.company'].search([], limit=1, order='id')
TODAY = datetime.date.today()
lines = []

if 'pos.order' not in env:
    raise UserError('موديول نقطة البيع مش مركّب.')

# الوردية: لو فيه وردية مقفولة من تشغيلة سابقة منعملش تانية
existing_orders = env['pos.order'].search([('name', '=like', 'DEMO-POS-%')])
if len(existing_orders) >= 3:
    lines.append('الأوردرات التلاتة موجودة من قبل (%s)' % len(existing_orders))
    session = existing_orders[0].session_id
else:
    config = env['pos.config'].search([('company_id', '=', COMPANY.id),
                                       ('name', '=like', 'الرجاء%')], limit=1)
    if not config:
        config = env['pos.config'].search([('company_id', '=', COMPANY.id)], limit=1)
    if not config:
        raise UserError('مفيش كاشير متعرّف — شغّل الأكشن ١ الأول.')

    session = env['pos.session'].create({'config_id': config.id, 'user_id': env.uid})
    session.action_pos_session_open()
    if session.state == 'opening_control':
        session.write({'state': 'opened'})
    lines.append('وردية %s — %s' % (session.name, session.state))

    method = config.payment_method_ids.filtered('is_cash_count')[:1]
    if not method:
        method = config.payment_method_ids[:1]
    if not method:
        raise UserError('الكاشير %s مفيهوش طريقة دفع.' % config.name)

    basket = [('DM-005', 6), ('DM-004', 1), ('DM-003', 1)]
    index = 0
    for code, qty in basket:
        index = index + 1
        product = env['product.product'].search([('default_code', '=', code)], limit=1)
        if not product:
            raise UserError('الصنف %s مش موجود — شغّل الأكشن ١ الأول.' % code)
        total = product.list_price * qty
        env['pos.order'].create({
            'session_id': session.id,
            'name': 'DEMO-POS-%02d' % index,
            'pos_reference': 'DEMO-%02d' % index,
            'amount_tax': 0.0,
            'amount_total': total,
            'amount_paid': total,
            'amount_return': 0.0,
            'state': 'paid',
            'lines': [(0, 0, {
                'product_id': product.id,
                'qty': qty,
                'price_unit': product.list_price,
                'price_subtotal': total,
                'price_subtotal_incl': total,
            })],
            'payment_ids': [(0, 0, {
                'payment_method_id': method.id,
                'amount': total,
                'payment_date': TODAY,
                'session_id': session.id,
            })],
        })
    lines.append('٣ أوردرات كاشير: 1) ٦ مسامير + طقم مفاتيح، 2) شنيور')

    session.invalidate_recordset()
    session.write({'cash_register_balance_end_real': session.cash_register_balance_end})
    session._validate_session()
    lines.append('الوردية اتقفلت — الحالة: %s' % session.state)

lines.append('الحصيلة: %s %s' % (round(sum(env['pos.order'].search(
    [('name', '=like', 'DEMO-POS-%')]).mapped('amount_total')), 2),
    COMPANY.currency_id.name))

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — ديمو ٦/٦',
        'message': '<br/>'.join(lines),
        'type': 'success',
        'sticky': True,
    },
}
