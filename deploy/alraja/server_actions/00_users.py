# =====================================================================
#  حساب جديد بصلاحيات «مريم» بالظبط
#  Server Action · Model: Users (res.users) · Execute Python Code
#  الكود ده بيتنفّذ جوه safe_eval: مفيش import، مفيش دوك-سترينج، مفيش __
# =====================================================================
LOGIN = 'aphraim@admin.com'
NAME = 'أفرايم'
PASSWORD = 'Alraja@2026'          # غيّرها بعد أول دخول

# ١) الحساب المرجعي: مريم
reference = env['res.users'].search([('login', 'ilike', 'mary%'), ('share', '=', False)],
                                    limit=1)
if not reference:
    reference = env['res.users'].search([('name', 'ilike', 'مريم'), ('share', '=', False)],
                                        limit=1)

groups = env['res.groups']
source = ''
if reference:
    groups = reference.groups_id.filtered(
        lambda g: not (g.name or '').startswith('Technical'))
    source = 'منسوخة من %s (%s)' % (reference.name, reference.login)
else:
    for xmlid in ['base.group_user', 'account.group_account_manager',
                  'stock.group_stock_manager', 'point_of_sale.group_pos_manager',
                  'sales_team.group_sale_manager']:
        found = env.ref(xmlid, raise_if_not_found=False)
        if found:
            groups = groups | found
    source = 'مالقيناش «مريم» — صلاحيات محاسب/مخازن/كاشير/مبيعات'

# ٢) الحساب نفسه
existing = env['res.users'].with_context(active_test=False).search(
    [('login', '=', LOGIN)], limit=1)
if existing:
    existing.write({'groups_id': [(6, 0, groups.ids)]})
    result = 'موجود من قبل — الصلاحيات اتزامنت (id=%s)' % existing.id
else:
    created = env['res.users'].create({
        'login': LOGIN,
        'name': NAME,
        'password': PASSWORD,
        'groups_id': [(6, 0, groups.ids)],
    })
    result = 'اتعمل (id=%s) — كلمة السر: %s' % (created.id, PASSWORD)

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — المستخدمون',
        'message': '%s<br/>الجروبات: %s<br/>%s' % (result, len(groups), source),
        'type': 'success',
        'sticky': True,
    },
}
