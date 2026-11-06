# =====================================================================
#  الرجاء للمعدات — الديمو (١ من ٦): اليوميات + الأطراف + الأصناف بالصور
#  Server Action · Model: Partners · Action To Run: Execute Python Code
#  شغّله مرة واحدة، وبعده 11 → 15 بالترتيب.
# =====================================================================
# صور الأصناف (128×128، مضغوطة عشان تتحط في الأكشن) — base64
IMAGES = {
    'DM-001': (
        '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'
    ),
    'DM-002': (
        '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'
    ),
    'DM-003': (
        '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'
    ),
    'DM-004': (
        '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'
    ),
    'DM-005': (
        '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'
    ),
    'DM-006': (
        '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'
        'IgDuY8WwAAAAAElFTkSuQmCC'
    ),
}


MARK = 'ALRAJA-DEMO'
COMPANY = env['res.company'].search([], limit=1, order='id')
lines = []

# علامة عالية: بنسجّل آخر قيد/حركة قبل الديمو، فالمسح بعد كده يعرف حدود الديمو
params = env['ir.config_parameter'].sudo()
if not params.get_param('alraja.demo.move_start'):
    last_move = env['account.move'].search([], order='id desc', limit=1)
    last_picking = env['stock.picking'].search([], order='id desc', limit=1)
    params.set_param('alraja.demo.move_start', last_move.id or 0)
    params.set_param('alraja.demo.picking_start', last_picking.id or 0)

# ١) اليوميات والنشاطين والكاشير — من معالج الإعداد اللي في الموديول
if 'cb.alraja.setup' in env:
    wizard = env['cb.alraja.setup'].create({'company_id': COMPANY.id})
    wizard.action_apply()
    wizard.unlink()
    lines.append('اليوميات والكاشير: جاهزين')
else:
    lines.append('تحذير: موديول cb_alraja_setup مش مركّب — اليوميات مش هتتعمل')

codes = ['CSH2C', 'CSH2B', 'BNK2C', 'BNK2B', 'SAL2B', 'POS', 'CHQIN', 'CHQOU']
missing = []
for code in codes:
    found = env['account.journal'].search([('code', '=', code),
                                           ('company_id', '=', COMPANY.id)], limit=1)
    if not found:
        missing.append(code)
lines.append('اليوميات الناقصة: %s' % (', '.join(missing) or 'مفيش'))

# ٢) الأطراف
PARTNERS = [
    ('ورشة النور للمعدات', 'customer_rank'),
    ('مصنع الدلتا للأسمنت', 'customer_rank'),
    ('مؤسسة الأمل للمقاولات', 'customer_rank'),
    ('شركة الفتح لعدد الورش', 'supplier_rank'),
    ('الحرية للتوريدات الصناعية', 'supplier_rank'),
]
made_partners = 0
for name, rank in PARTNERS:
    found = env['res.partner'].search([('name', '=', name), ('ref', '=', MARK)], limit=1)
    if not found:
        env['res.partner'].create({'name': name, 'ref': MARK, rank: 1})
        made_partners += 1
lines.append('أطراف جديدة: %s' % made_partners)

# ٣) التصنيف والأصناف بصورها
category = env['product.category'].search([('name', '=', 'معدات وقطع غيار (ديمو)')], limit=1)
if not category:
    category = env['product.category'].create({
        'name': 'معدات وقطع غيار (ديمو)',
        'property_cost_method': 'average',
        'property_valuation': 'manual_periodic',
    })

PRODUCTS = [
    ('موتور كهربائي ٣ حصان', 'DM-001', 8500.0, 11500.0),
    ('بمبة مياه ١ بوصة', 'DM-002', 3200.0, 4500.0),
    ('شنيور هيلتي ٨٠٠ واط', 'DM-003', 5400.0, 7200.0),
    ('طقم مفاتيح ١٢ قطعة', 'DM-004', 950.0, 1450.0),
    ('مسامير صاج (علبة ١٠٠)', 'DM-005', 180.0, 260.0),
    ('ضاغط هواء ٥٠ لتر', 'DM-006', 12800.0, 16500.0),
]
made_products = 0
for name, code, cost, price in PRODUCTS:
    values = {
        'name': name,
        'default_code': code,
        'type': 'product',
        'categ_id': category.id,
        'standard_price': cost,
        'list_price': price,
        'available_in_pos': True,
        'sale_ok': True,
        'purchase_ok': True,
    }
    if code in IMAGES:          # الصور اختيارية — لو شلت الديكشنري الأصناف تتعمل عادي
        values['image_1920'] = IMAGES[code]
    found = env['product.product'].search([('default_code', '=', code)], limit=1)
    if found:
        found.write(values)
    else:
        env['product.template'].create(values)
        made_products += 1
lines.append('أصناف جديدة بصور: %s' % made_products)
lines.append('الشركة: %s — العملة: %s' % (COMPANY.name, COMPANY.currency_id.name))

# ٤) النتيجة على الشاشة
action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — ديمو ١/٦',
        'message': '<br/>'.join(lines),
        'type': 'success',
        'sticky': True,
    },
}
