#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alraja on IR Server — المستخدمون.

The workshop asked for one more account, *exactly like مريم's* — same rights, so
the new person can do what مريم does without anybody re-ticking permissions by
hand. This script copies the **groups** of a reference account (مريم) onto a list
of new accounts, and it never invents a password silently: either you pass one,
or it generates one and prints it **once**, on screen.

Run
---
::

    odoo-bin shell -d <db> --no-http \\
        --addons-path=odoo/addons,addons,custom_addons,"Ragaa Modules" \\
        < deploy/alraja/users.py

Environment::

    ALRAJA_USERS='aphraim@admin.com|أفرايم'      # login|name, comma separated
    ALRAJA_REFERENCE_USER=mariam@...             # default: searched by name «مريم»
    ALRAJA_PASSWORD=...                          # default: generated and printed
    ALRAJA_COMPANY_ID=1
    ALRAJA_SYNC_GROUPS=1                         # re-copy groups onto existing users

Idempotent: an account that exists is reported, not duplicated.
"""

import os
import secrets
import string
from datetime import datetime

try:
    env                                    # noqa: F821 — provided by `odoo-bin shell`
except NameError:                          # pragma: no cover
    print('This script must be piped into `odoo-bin shell < deploy/alraja/users.py`.')
    raise SystemExit(2)

DEFAULT_USERS = 'aphraim@admin.com|أفرايم'
ALWAYS = ['base.group_user']


def parse(spec):
    users = []
    for chunk in spec.split(','):
        chunk = chunk.strip()
        if not chunk:
            continue
        login, _, name = chunk.partition('|')
        users.append((login.strip(), (name or login).strip()))
    return users


def company_of():
    company_id = os.environ.get('ALRAJA_COMPANY_ID')
    if company_id:
        return env['res.company'].browse(int(company_id)).exists()   # noqa: F821
    return env['res.company'].search([], limit=1, order='id')        # noqa: F821


def reference_user():
    explicit = os.environ.get('ALRAJA_REFERENCE_USER')
    if explicit:
        return env['res.users'].search([('login', '=', explicit)], limit=1)  # noqa: F821
    User = env['res.users']                                                   # noqa: F821
    for domain in ([('name', 'ilike', 'مريم')], [('name', 'ilike', 'mariam')],
                   [('name', 'ilike', 'maryam')], [('login', 'ilike', 'mary%')]):
        found = User.search(domain + [('share', '=', False)], limit=1)
        if found:
            return found
    return User.browse()


def generate_password():
    alphabet = string.ascii_letters + string.digits
    # Readable enough to be typed by hand, long enough not to be guessed.
    return ''.join(secrets.choice(alphabet) for _ in range(6)) + '-' + \
        ''.join(secrets.choice(alphabet) for _ in range(6))


company = company_of()
if not company:
    raise SystemExit('No company found.')

reference = reference_user()
groups = reference.groups_id.filtered(lambda g: g.name and not g.name.startswith('Technical'))
if reference:
    base_groups = groups | env.ref('base.group_user')                          # noqa: F821
else:
    # No مريم in this database: fall back to what a workshop accountant/manager
    # needs, and say so loudly in the report.
    base_groups = env['res.groups'].browse()                                 # noqa: F821
    for xmlid in ('base.group_user', 'account.group_account_manager',
                  'stock.group_stock_manager', 'point_of_sale.group_pos_manager',
                  'sales_team.group_sale_manager'):
        group = env.ref(xmlid, raise_if_not_found=False)                      # noqa: F821
        if group:
            base_groups |= group

password = os.environ.get('ALRAJA_PASSWORD') or generate_password()
wanted = parse(os.environ.get('ALRAJA_USERS') or DEFAULT_USERS)
sync = os.environ.get('ALRAJA_SYNC_GROUPS') == '1'

rows = []
for login, name in wanted:
    existing = env['res.users'].with_context(active_test=False).search(          # noqa: F821
        [('login', '=', login)], limit=1)
    if existing:
        if sync:
            existing.write({'groups_id': [(6, 0, base_groups.ids)],
                            'company_id': company.id,
                            'company_ids': [(6, 0, [company.id])]})
            rows.append((login, name, 'موجود — الصلاحيات اتزامنت', '—'))
        else:
            rows.append((login, name, 'موجود — مفيش تغيير', '—'))
        continue

    user = env['res.users'].create({                                          # noqa: F821
        'login': login,
        'name': name,
        'password': password,
        'company_id': company.id,
        'company_ids': [(6, 0, [company.id])],
        'groups_id': [(6, 0, base_groups.ids)],
    })
    rows.append((login, name, 'اتعمل (id=%s)' % user.id,
                 password if not os.environ.get('ALRAJA_PASSWORD') else 'كما المُدخل'))

lines = [
    '# مستخدمو «الرجاء للمعدات» — %s' % env.cr.dbname,                        # noqa: F821
    '',
    '* التاريخ: %s' % datetime.now().strftime('%Y-%m-%d %H:%M'),
    '* الشركة: %s (id=%s)' % (company.name, company.id),
    '* الحساب المرجعي: %s' % (('%s — %s' % (reference.name, reference.login))
                              if reference else 'مالقيناش «مريم» — استخدمنا صلاحيات '
                                                'محاسب/مخازن/كاشير/مبيعات الافتراضية'),
    '* عدد الجروبات المنسوخة: %s' % len(base_groups),
    '',
    '| الدخول | الاسم | الحالة | كلمة السر |',
    '| --- | --- | --- | --- |',
]
for login, name, state, secret in rows:
    lines.append('| %s | %s | %s | %s |' % (login, name, state, secret))

lines += [
    '',
    '## الجروبات المنسوخة',
    '',
]
for group in base_groups:
    lines.append('* %s' % (group.full_name or group.name))

if any(row[3] not in ('—', 'كما المُدخل') for row in rows):
    lines += ['', '**كلمة السر دي بتظهر مرة واحدة هنا — غيّرها من أول دخول.**']

print('\n'.join(lines))

# `odoo-bin shell` rolls back on exit; the accounts must survive it.
if any(row[2].startswith(('اتعمل', 'موجود — الصلاحيات')) for row in rows):
    env.cr.commit()                                                           # noqa: F821
    print('')
    print('ALRAJA USERS: committed.')
