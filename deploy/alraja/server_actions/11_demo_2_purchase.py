# =====================================================================
#  الرجاء للمعدات — الديمو (٢ من ٦): استلام من مورد + فاتورة مورد + دفعة جزئية
#  Server Action · Model: Partners · Execute Python Code
#  لازم يكون 10_demo_1_assets اشتغل قبله.
# =====================================================================
MARK = 'ALRAJA-DEMO'
COMPANY = env['res.company'].search([], limit=1, order='id')
TODAY = datetime.date.today()
lines = []

PRODUCTS = [
    ('DM-001', 12),
    ('DM-002', 20),
    ('DM-003', 15),
    ('DM-004', 40),
    ('DM-005', 120),
    ('DM-006', 6),
]
by_code = {}
for code, qty in PRODUCTS:
    product = env['product.product'].search([('default_code', '=', code)], limit=1)
    if not product:
        raise UserError('الصنف %s مش موجود — شغّل الأكشن ١ الأول.' % code)
    by_code[code] = product

Journal = env['account.journal']
journal = lambda code: Journal.search([('code', '=', code),                      # noqa: E731
                                       ('company_id', '=', COMPANY.id)], limit=1)

supplier = env['res.partner'].search([('name', '=', 'شركة الفتح لعدد الورش')], limit=1)
if not supplier:
    raise UserError('المورد مش موجود — شغّل الأكشن ١ الأول.')

# ١) الاستلام
warehouse = env['stock.warehouse'].search([('company_id', '=', COMPANY.id)], limit=1)
picking_type = warehouse.in_type_id or env['stock.picking.type'].search(
    [('code', '=', 'incoming'), ('company_id', '=', COMPANY.id)], limit=1)
source = picking_type.default_location_src_id
if not source:
    source = env.ref('stock.stock_location_suppliers', raise_if_not_found=False)
if not source:
    source = warehouse.view_location_id
destination = picking_type.default_location_dest_id or warehouse.lot_stock_id

existing = env['stock.picking'].search([('origin', '=', MARK),
                                        ('partner_id', '=', supplier.id)], limit=1)
if existing:
    picking = existing
    lines.append('استلام موجود من قبل: %s' % picking.name)
else:
    moves = []
    for code, qty in PRODUCTS:
        product = by_code[code]
        moves.append((0, 0, {
            'name': product.display_name,
            'product_id': product.id,
            'product_uom': product.uom_id.id,
            'product_uom_qty': qty,
            'price_unit': product.standard_price,
            'location_id': source.id,
            'location_dest_id': destination.id,
        }))
    picking = env['stock.picking'].create({
        'picking_type_id': picking_type.id,
        'partner_id': supplier.id,
        'origin': MARK,
        'location_id': source.id,
        'location_dest_id': destination.id,
        'move_ids': moves,
    })
    picking.action_confirm()
    picking.action_assign()
    for move in picking.move_ids:
        # safe_eval بيمنع `move.quantity = ...` (STORE_ATTR)، فبنكتب بـ write()
        move.write({'quantity': move.product_uom_qty, 'picked': True})
    picking.with_context(skip_sanity_check=True).button_validate()
    if picking.state != 'done':
        picking._action_done()
    lines.append('استلام %s — %s سطر' % (picking.name, len(picking.move_ids)))

# ٢) فاتورة المورد
bill = env['account.move'].search([('move_type', '=', 'in_invoice'),
                                   ('partner_id', '=', supplier.id),
                                   ('ref', '=', MARK)], limit=1)
if bill:
    lines.append('فاتورة مورد موجودة من قبل: %s' % bill.name)
else:
    bill_journal = Journal.search([('type', '=', 'purchase'),
                                   ('company_id', '=', COMPANY.id)], limit=1)
    if not bill_journal:
        bill_journal = journal('BNK2C')
    bill_lines = []
    for code, qty in PRODUCTS:
        product = by_code[code]
        bill_lines.append((0, 0, {
            'product_id': product.id,
            'name': product.display_name,
            'quantity': qty,
            'price_unit': product.standard_price,
            'tax_ids': [(6, 0, [])],
        }))
    bill = env['account.move'].create({
        'move_type': 'in_invoice',
        'partner_id': supplier.id,
        'journal_id': bill_journal.id,
        'invoice_date': TODAY - datetime.timedelta(days=20),
        'ref': MARK,
        'invoice_line_ids': bill_lines,
    })
    bill.action_post()
    lines.append('فاتورة مورد %s — %s %s' % (bill.name, round(bill.amount_total, 2),
                                              COMPANY.currency_id.name))

# ٣) دفعة نص المبلغ (الفاتورة تفضل مفتوحة — ده المقصود)
half = round(bill.amount_total / 2, 2)
already = env['account.payment'].search_count([('partner_id', '=', supplier.id),
                                               ('amount', '=', half)])
if bill.payment_state in ('not_paid', 'partial') and not already:
    wizard = env['account.payment.register'].with_context(
        active_model='account.move', active_ids=bill.ids,
    ).create({
        'amount': bill.amount_total / 2,
        'journal_id': journal('BNK2C').id,
        'payment_date': TODAY - datetime.timedelta(days=10),
    })
    wizard.action_create_payments()
    lines.append('دفعة جزئية %s %s' % (half, COMPANY.currency_id.name))
else:
    lines.append('الدفعة موجودة أو الفاتورة مسدّدة — مفيش حاجة اتعملت')

lines.append('حالة فاتورة المورد: %s' % bill.payment_state)

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — ديمو ٢/٦',
        'message': '<br/>'.join(lines),
        'type': 'success',
        'sticky': True,
    },
}
