# =====================================================================
#  الرجاء للمعدات — الديمو (٣ من ٦): بيع B2C + بيع B2B (مركز التكلفة تلقائي)
#  Server Action · Model: Partners · Execute Python Code
# =====================================================================
MARK = 'ALRAJA-DEMO'
COMPANY = env['res.company'].search([], limit=1, order='id')
TODAY = datetime.date.today()
lines = []

Journal = env['account.journal']
journal = lambda code: Journal.search([('code', '=', code),                      # noqa: E731
                                       ('company_id', '=', COMPANY.id)], limit=1)


def sale_journal():
    standard = journal('INV')
    if standard:
        return standard
    return Journal.search([('type', '=', 'sale'), ('code', '!=', 'SAL2B'),
                           ('company_id', '=', COMPANY.id)], limit=1)


def product(code):
    found = env['product.product'].search([('default_code', '=', code)], limit=1)
    if not found:
        raise UserError('الصنف %s مش موجود — شغّل الأكشن ١ الأول.' % code)
    return found


# ١) بيع B2C
customer = env['res.partner'].search([('name', '=', 'ورشة النور للمعدات')], limit=1)
existing = env['account.move'].search([('move_type', '=', 'out_invoice'),
                                       ('partner_id', '=', customer.id),
                                       ('ref', '=', MARK)], limit=1)
if existing:
    lines.append('فاتورة B2C موجودة من قبل: %s' % existing.name)
else:
    item = product('DM-004')
    invoice = env['account.move'].create({
        'move_type': 'out_invoice',
        'partner_id': customer.id,
        'journal_id': sale_journal().id,
        'invoice_date': TODAY - datetime.timedelta(days=6),
        'ref': MARK,
        'invoice_line_ids': [(0, 0, {
            'product_id': item.id,
            'name': item.display_name,
            'quantity': 4,
            'price_unit': item.list_price,
            'tax_ids': [(6, 0, [])],
        })],
    })
    invoice.action_post()
    lines.append('بيع B2C: %s — %s %s (%s)' % (invoice.name, round(invoice.amount_total, 2),
                                               COMPANY.currency_id.name, invoice.journal_id.code))

# ٢) بيع B2B — من يومية SAL2B، والموديول بيحط مركز التكلفة لوحده
b2b_customer = env['res.partner'].search([('name', '=', 'مصنع الدلتا للأسمنت')], limit=1)
existing = env['account.move'].search([('move_type', '=', 'out_invoice'),
                                       ('partner_id', '=', b2b_customer.id),
                                       ('ref', '=', MARK)], limit=1)
if existing:
    lines.append('فاتورة B2B موجودة من قبل: %s' % existing.name)
else:
    b2b_journal = journal('SAL2B')
    if not b2b_journal:
        raise UserError('يومية SAL2B مش موجودة — شغّل الأكشن ١ (أو راجع إعداد اليوميات).')
    product_a = product('DM-001')
    product_b = product('DM-006')
    invoice = env['account.move'].create({
        'move_type': 'out_invoice',
        'partner_id': b2b_customer.id,
        'journal_id': b2b_journal.id,
        'invoice_date': TODAY - datetime.timedelta(days=3),
        'ref': MARK,
        'invoice_line_ids': [
            (0, 0, {'product_id': product_a.id, 'name': product_a.display_name,
                    'quantity': 2, 'price_unit': product_a.list_price,
                    'tax_ids': [(6, 0, [])]}),
            (0, 0, {'product_id': product_b.id, 'name': product_b.display_name,
                    'quantity': 1, 'price_unit': product_b.list_price,
                    'tax_ids': [(6, 0, [])]}),
        ],
    })
    # الموديول بيحط التوزيع التحليلي تلقائي من اليومية؛ من غيره بنحطه هنا بالنص
    # (نفس النتيجة على الفاتورة، بس مش هيتكرر تلقائي على اللي بعدها).
    forced = False
    analytic_b2b = env['account.analytic.account'].search(
        [('name', '=', 'الرجاء B2B')], limit=1)
    if analytic_b2b and not invoice.invoice_line_ids[0].analytic_distribution:
        invoice.invoice_line_ids.write(
            {'analytic_distribution': {str(analytic_b2b.id): 100}})
        forced = True
    invoice.action_post()
    analytic_ok = bool(invoice.invoice_line_ids[0].analytic_distribution)
    lines.append('بيع B2B: %s — %s %s — مركز التكلفة: %s' % (
        invoice.name, round(invoice.amount_total, 2), COMPANY.currency_id.name,
        'أيوه (اتحط من الأكشن)' if forced else
        ('أيوه (تلقائي)' if analytic_ok else 'لأ')))

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — ديمو ٣/٦',
        'message': '<br/>'.join(lines),
        'type': 'success',
        'sticky': True,
    },
}
