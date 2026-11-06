#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alraja — إنشاء حساب بصلاحيات «مريم» من غير شِل على السيرفر.

ليه السكريبت ده موجود
---------------------
`users.py` بيتشغّل بـ `odoo-bin shell`، يعني لازم يكون معاك تيرمنال على السيرفر.
لو مش معاك غير المتصفح، فيه طريقتين:

* **Server Action** في الواجهة: أودو بينفّذ الكود جوه `safe_eval` — ممنوع `import`
  وممنوع أي اسم فيه `__` (وده اللي بيطلع `Access to forbidden name '__doc__'`
  لما يتحط فيه سكريبت كامل بدوك-سترينج).
* **السكريبت ده**: بيتصل بالـ JSON-RPC من جهازك زي أي برنامج تاني، فمفيش ساندبوكس
  ومفيش قيود، ومابيحتاجش SSH.

التشغيل
-------
::

    python3 deploy/alraja/users_rpc.py \\
        --url https://odoo16.shadyjad.com --db <اسم الداتابيز> \\
        --login me@shadyjad.com --password '...' \\
        --users 'aphraim@admin.com|أفرايم'

أو بمتغيرات بيئة::

    ALRAJA_URL / ALRAJA_DB / ALRAJA_LOGIN / ALRAJA_PASSWORD / ALRAJA_USERS

المتغيرات الاختيارية::

    --reference 'مريم'          اسم أو login الحساب المرجعي (افتراضي: مريم)
    --user-password '...'      كلمة سر للحسابات الجديدة (افتراضي: تُولَّد وتُطبع مرة)
    --sync                     يزامن الجروبات على حساب موجود كمان
    --dry-run                  يقول هيعمل إيه من غير ما يكتب

الخروج: 0 = تمام · 1 = فشل التحقق أو خطأ من السيرفر.
"""

import argparse
import os
import secrets
import string
import sys
import xmlrpc.client

DEFAULT_FALLBACK_GROUPS = [
    ('base', 'group_user'),
    ('account', 'group_account_manager'),
    ('stock', 'group_stock_manager'),
    ('point_of_sale', 'group_pos_manager'),
    ('sales_team', 'group_sale_manager'),
]


def connect(url, db, login, password):
    """Return (uid, models) or raise SystemExit with a readable reason."""
    url = url.rstrip('/')
    common = xmlrpc.client.ServerProxy('%s/xmlrpc/2/common' % url, allow_none=True)
    try:
        uid = common.authenticate(db, login, password, {})
    except xmlrpc.client.ProtocolError as error:
        raise SystemExit('مش قادر أوصل لـ %s: %s' % (url, error))
    except xmlrpc.client.Fault as error:
        raise SystemExit('السيرفر رفض الطلب: %s' % error.faultString)
    if not uid:
        raise SystemExit('بيانات الدخول غلط أو الداتابيز «%s» مش موجودة '
                         '(المستخدم لازم يكون Administrator).' % db)
    models = xmlrpc.client.ServerProxy('%s/xmlrpc/2/object' % url, allow_none=True)
    return uid, models


def call(models, db, uid, password, model, method, *args, **kwargs):
    try:
        return models.execute_kw(db, uid, password, model, method, list(args), kwargs)
    except xmlrpc.client.Fault as error:
        raise SystemExit('فشل %s.%s: %s' % (model, method, error.faultString))


def generate_password():
    alphabet = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(6)) + '-' + \
        ''.join(secrets.choice(alphabet) for _ in range(6))


def parse_users(spec):
    out = []
    for chunk in spec.split(','):
        chunk = chunk.strip()
        if not chunk:
            continue
        login, _, name = chunk.partition('|')
        out.append((login.strip(), (name or login).strip()))
    return out


def find_reference(models, db, uid, password, wanted):
    domain = ['|', ('login', '=', wanted), ('name', 'ilike', wanted), ('share', '=', False)]
    ids = call(models, db, uid, password, 'res.users', 'search', domain, limit=1)
    if not ids:
        return None
    return call(models, db, uid, password, 'res.users', 'read', ids, ['name', 'login',
                                                                     'groups_id'])[0]


def fallback_groups(models, db, uid, password):
    groups = []
    for module, name in DEFAULT_FALLBACK_GROUPS:
        ids = call(models, db, uid, password, 'ir.model.data', 'search',
                   [('module', '=', module), ('name', '=', name), ('model', '=', 'res.groups')],
                   limit=1)
        if not ids:
            continue
        row = call(models, db, uid, password, 'ir.model.data', 'read', ids, ['res_id'])[0]
        groups.append(row['res_id'])
    return groups


def main(argv=None):
    parser = argparse.ArgumentParser(description='Create Alraja users through JSON-RPC.')
    parser.add_argument('--url', default=os.environ.get('ALRAJA_URL'))
    parser.add_argument('--db', default=os.environ.get('ALRAJA_DB'))
    parser.add_argument('--login', default=os.environ.get('ALRAJA_LOGIN'))
    parser.add_argument('--password', default=os.environ.get('ALRAJA_PASSWORD'))
    parser.add_argument('--users', default=os.environ.get('ALRAJA_USERS',
                                                          'aphraim@admin.com|أفرايم'))
    parser.add_argument('--reference', default=os.environ.get('ALRAJA_REFERENCE_USER',
                                                              'مريم'))
    parser.add_argument('--user-password', default=os.environ.get('ALRAJA_USER_PASSWORD'))
    parser.add_argument('--sync', action='store_true',
                        default=os.environ.get('ALRAJA_SYNC_GROUPS') == '1')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)

    missing = [flag for flag, value in (('--url', args.url), ('--db', args.db),
                                        ('--login', args.login), ('--password', args.password))
               if not value]
    if missing:
        parser.error('محتاج: %s' % ', '.join(missing))

    uid, models = connect(args.url, args.db, args.login, args.password)

    # On this stack `cb_dev_guard` takes the right to create users away from
    # every administrator except the technical one, so say that up front instead
    # of letting a later call fail with Odoo's group list.
    allowed = call(models, args.db, uid, args.password, 'res.users',
                   'check_access_rights', 'create', raise_exception=False)
    if not allowed:
        raise SystemExit(
            'الحساب «%s» مش مسموح له ينشئ مستخدمين.\n'
            'موديول cb_dev_guard بيسحب صلاحية إنشاء المستخدمين من كل الأدمنز ما عدا\n'
            'الحساب التقني (me@shadyjad.com أو مجموعة «CareerBook Technical '
            'Administrator»).\n'
            'دخّل بالحساب التقني، أو ضيف حسابك للمجموعة دي، وبعدين شغّل السكريبت '
            'تاني.' % args.login)

    companies = call(models, args.db, uid, args.password, 'res.company', 'search', [],
                     limit=1)
    company_id = companies[0] if companies else False

    reference = find_reference(models, args.db, uid, args.password, args.reference)
    if reference:
        group_ids = reference['groups_id'] or []
        source = '%s — %s' % (reference['name'], reference['login'])
    else:
        group_ids = fallback_groups(models, args.db, uid, args.password)
        source = ('مالقيناش «%s» — استخدمنا صلاحيات محاسب/مخازن/كاشير/مبيعات'
                  % args.reference)

    user_password = args.user_password or generate_password()
    rows = []
    for login, name in parse_users(args.users):
        existing = call(models, args.db, uid, args.password, 'res.users', 'search',
                        [('login', '=', login)], limit=1)
        if existing:
            if args.sync:
                if not args.dry_run:
                    call(models, args.db, uid, args.password, 'res.users', 'write',
                         existing, {'groups_id': [(6, 0, group_ids)]})
                rows.append((login, name, 'موجود — الصلاحيات اتزامنت', '—'))
            else:
                rows.append((login, name, 'موجود — مفيش تغيير (زود --sync)', '—'))
            continue
        if args.dry_run:
            rows.append((login, name, 'هيتعمل (dry-run)', '—'))
            continue
        values = {'login': login, 'name': name, 'password': user_password,
                  'groups_id': [(6, 0, group_ids)]}
        if company_id:
            values['company_id'] = company_id
            values['company_ids'] = [(6, 0, [company_id])]
        new_id = call(models, args.db, uid, args.password, 'res.users', 'create', values)
        rows.append((login, name, 'اتعمل (id=%s)' % new_id,
                     user_password if not args.user_password else 'كما المُدخل'))

    print('# المستخدمون — %s' % args.db)
    print('')
    print('* الحساب المرجعي: %s' % source)
    print('* عدد الجروبات المنسوخة: %s' % len(group_ids))
    print('')
    print('| الدخول | الاسم | الحالة | كلمة السر |')
    print('| --- | --- | --- | --- |')
    for row in rows:
        print('| %s | %s | %s | %s |' % row)
    if any(row[3] not in ('—', 'كما المُدخل') for row in rows):
        print('')
        print('**كلمة السر دي بتظهر مرة واحدة — غيّرها من أول دخول.**')
    return 0


if __name__ == '__main__':
    sys.exit(main())
