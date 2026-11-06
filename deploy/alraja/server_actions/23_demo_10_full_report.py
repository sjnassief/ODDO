# =====================================================================
#  الرجاء للمعدات — الديمو (١٠ من ١٠): تقرير الدورة الكاملة
#  بيسرد كل مستندات الديمو بحالتها — للعرض على العميل / سكرين شوت
#  Server Action · Model: Partners · Execute Python Code · قراءة فقط
# =====================================================================
COMPANY = env['res.company'].search([], limit=1, order='id')
CURRENCY = COMPANY.currency_id.name
lines = []


def block(title, model, domain, label_field='name', limit=6):
    if model not in env:
        lines.append('<b>%s</b>: الموديول مش مركّب' % title)
        return
    records = env[model].search(domain, order='id', limit=limit)
    if not records:
        lines.append('<b>%s</b>: مفيش' % title)
        return
    items = []
    for record in records:
        amount = ''
        for field_name in ('amount_total', 'amount', 'amount_residual'):
            if field_name in record._fields and record[field_name]:
                amount = ' %s' % round(record[field_name], 2)
                break
        items.append('%s [%s]%s' % (record[label_field], record.state, amount))
    lines.append('<b>%s</b> (%s): %s' % (title, len(records), ' · '.join(items)))


block('طلبات عروض الأسعار (RFQ) — مشتريات', 'purchase.order',
      [('state', 'in', ('draft', 'sent'))])
block('أوامر الشراء', 'purchase.order', [('state', 'in', ('purchase', 'done'))])
block('أوامر استلام من المورد', 'stock.picking',
      [('picking_type_code', '=', 'incoming'), ('state', '=', 'done')])
block('فواتير المورد', 'account.move',
      [('move_type', '=', 'in_invoice'), ('state', '=', 'posted')], limit=4)

block('عروض الأسعار (مبيعات)', 'sale.order', [('state', 'in', ('draft', 'sent'))])
block('أوامر البيع', 'sale.order', [('state', '=', 'sale')])
block('فواتير العملاء', 'account.move',
      [('move_type', '=', 'out_invoice'), ('state', '=', 'posted')], limit=4)
block('فواتير آجلة مفتوحة', 'account.move',
      [('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
       ('payment_state', 'in', ('not_paid', 'partial'))], limit=4)
block('الشيكات', 'cb.cheque', [('name', '!=', False)], limit=6)
block('سحبات B2B', 'cb.internal.advance', [('name', '!=', False)], limit=4)
block('تسويات B2B', 'cb.b2b.settlement', [('name', '!=', False)], limit=4)

receivable = env['account.move'].search([
    ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
    ('payment_state', 'in', ('not_paid', 'partial')),
])
lines.append('<b>إجمالي الآجل المستحق</b>: %s %s' % (
    round(sum(receivable.mapped('amount_residual')), 2), CURRENCY))

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — الدورة الكاملة (%s)' % COMPANY.name,
        'message': '<br/>'.join(lines),
        'type': 'info',
        'sticky': True,
    },
}
