# =====================================================================
#  الرجاء للمعدات — الديمو (٤ من ٦): سحبة B2B داخلية + تسوية بين البنكين
#  Server Action · Model: Partners · Execute Python Code
# =====================================================================
MARK = 'ALRAJA-DEMO'
COMPANY = env['res.company'].search([], limit=1, order='id')
lines = []

if 'cb.internal.advance' not in env:
    raise UserError('موديول cb_b2b_flow مش مركّب — الأكشن ده محتاجه.')

Journal = env['account.journal']
journal = lambda code: Journal.search([('code', '=', code),                      # noqa: E731
                                       ('company_id', '=', COMPANY.id)], limit=1)
Analytic = env['account.analytic.account']
analytic = lambda name: Analytic.search([('name', '=', name)], limit=1)          # noqa: E731

advance = env['cb.internal.advance'].search([('name', '=', 'DM-B2B-001')], limit=1)
if advance:
    lines.append('السحبة موجودة من قبل: %s' % advance.name)
else:
    shelf = env['stock.location'].search([('name', '=', 'التوريدات'),
                                          ('usage', '=', 'internal')], limit=1)
    if not shelf:
        raise UserError('رف «التوريدات» مش موجود — شغّل الأكشن ١ (معالج الإعداد) الأول.')
    warehouse = env['stock.warehouse'].search([('company_id', '=', COMPANY.id)], limit=1)
    customer = env['res.partner'].search([('name', '=', 'مصنع الدلتا للأسمنت')], limit=1)
    product = env['product.product'].search([('default_code', '=', 'DM-002')], limit=1)

    values = {
        'name': 'DM-B2B-001',
        'source_location_id': warehouse.lot_stock_id.id,
        'dest_location_id': shelf.id,
        'partner_id': customer.id,
        'line_ids': [(0, 0, {'product_id': product.id, 'quantity': 3})],
    }
    from_analytic = analytic('الرجاء B2C')
    to_analytic = analytic('الرجاء B2B')
    if from_analytic:
        values['analytic_from_id'] = from_analytic.id
    if to_analytic:
        values['analytic_to_id'] = to_analytic.id
    advance = env['cb.internal.advance'].create(values)
    advance.action_pull()
    lines.append('سحبة %s — %s %s (من رف المخزن لرف التوريدات)' % (
        advance.name, round(advance.amount_total, 2), COMPANY.currency_id.name))

settlement = env['cb.b2b.settlement'].search([('name', '=', 'DM-SET-001')], limit=1)
if settlement:
    lines.append('التسوية موجودة من قبل: %s' % settlement.name)
else:
    values = {
        'name': 'DM-SET-001',
        'journal_from_id': journal('BNK2B').id,
        'journal_to_id': journal('BNK2C').id,
        'advance_line_ids': [(0, 0, {'advance_id': advance.id,
                                     'amount': advance.amount_open})],
    }
    settlement = env['cb.b2b.settlement'].create(values)
    settlement.action_post()
    lines.append('تسوية %s — %s %s (من بنك B2B لبنك B2C)' % (
        settlement.name, round(settlement.amount_total, 2), COMPANY.currency_id.name))

lines.append('حالة السحبة بعد التسوية: %s' % advance.state)

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — ديمو ٤/٦',
        'message': '<br/>'.join(lines),
        'type': 'success',
        'sticky': True,
    },
}
