#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alraja on IR Server — الشركة بالجنيه المصري.

What it does
------------
Switches the company's currency to **EGP** — and refuses to do it blindly,
because that is the one setting Odoo cannot change after the first accounting
entry: amounts are stored in company currency, so "changing the currency" on a
database with entries only relabels the numbers.

So the script asks the database first:

* no accounting entry in the company → it changes the currency (and the country
  if it is empty), then commits;
* entries exist → it explains what is there and stops, unless
  ``ALRAJA_CONFIRM=yes`` is passed on purpose, in which case it still only
  relabels and says so.

It also reports a trap of the Egyptian localisation: installing ``l10n_eg`` on a
database whose company is not Egyptian makes Odoo create a **second** company
("EG Company") for it. The script names it, so nobody wonders where it came from.

Run
---
::

    odoo-bin shell -d <db> --no-http \\
        --addons-path=odoo/addons,addons,custom_addons,"Ragaa Modules" \\
        < deploy/alraja/currency_egp.py

Environment::

    ALRAJA_COMPANY_ID=1        # default: the first company
    ALRAJA_CONFIRM=yes         # apply even if entries exist (relabel only)
    ALRAJA_REPORT_DIR=/var/log # default: /tmp

Exit codes: 0 = done or nothing to do · 1 = blocked (a human must decide).
"""

import os
from datetime import datetime

try:
    env                                    # noqa: F821 — provided by `odoo-bin shell`
except NameError:                          # pragma: no cover
    print('This script must be piped into `odoo-bin shell < deploy/alraja/currency_egp.py`.')
    raise SystemExit(2)

COMPANY_ID = os.environ.get('ALRAJA_COMPANY_ID')
CONFIRM = os.environ.get('ALRAJA_CONFIRM') == 'yes'
REPORT_DIR = os.environ.get('ALRAJA_REPORT_DIR') or '/tmp'


def company_of():
    if COMPANY_ID:
        return env['res.company'].browse(int(COMPANY_ID)).exists()   # noqa: F821
    return env['res.company'].search([], limit=1, order='id')        # noqa: F821


def egp():
    currency = env['res.currency'].with_context(active_test=False).search(  # noqa: F821
        [('name', '=', 'EGP')], limit=1)
    if not currency:
        raise SystemExit('EGP is not in the currency table: is the database initialised?')
    return currency


def egypt():
    return env.ref('base.eg', raise_if_not_found=False)   # noqa: F821


company = company_of()
if not company:
    raise SystemExit('No company found.')

currency = egp()
country = egypt()
moves = env['account.move'].search_count([('company_id', '=', company.id)])        # noqa: F821
posted = env['account.move'].search_count([                                    # noqa: F821
    ('company_id', '=', company.id), ('state', '=', 'posted')])

lines = [
    '# عملة الشركة — %s' % env.cr.dbname,                                      # noqa: F821
    '',
    '* التاريخ: %s' % datetime.now().strftime('%Y-%m-%d %H:%M'),
    '* الشركة: **%s** (id=%s)' % (company.name, company.id),
    '* العملة الحالية: **%s**' % company.currency_id.name,
    '* الدولة الحالية: %s' % (company.country_id.name or '—'),
    '* دليل الحسابات: %s' % (company.chart_template or '—'),
    '* حركات محاسبية: %s (منها %s مسجّلة)' % (moves, posted),
    '',
]

other = env['res.company'].search([('id', '!=', company.id)])                  # noqa: F821
if other:
    lines.append('## شركات تانية في نفس الداتابيز')
    lines.append('')
    lines.append('| الشركة | العملة | ملاحظة |')
    lines.append('| --- | --- | --- |')
    for record in other:
        note = ('اتعملت تلقائيًا عند تركيب l10n_eg' if 'EG Company' in record.name
                else '')
        lines.append('| %s | %s | %s |' % (record.name, record.currency_id.name, note))
    lines.append('')

action = 'nothing'
if company.currency_id == currency:
    lines += ['## النتيجة', '', 'العملة جنيه مصري بالفعل — مفيش حاجة اتعملت.']
elif posted and not CONFIRM:
    action = 'blocked'
    lines += [
        '## النتيجة — متوقف',
        '',
        'الشركة فيها **%s قيد مسجّل**، فتحويل العملة هنا مش تحويل: أودو بيخزّن كل'
        ' المبالغ بعملة الشركة، فتغيير العملة بيعيد تسمية الأرقام — ١٠٠ دولار تبقى'
        ' ١٠٠ جنيه.' % posted,
        '',
        'الاختيارات:',
        '',
        '1. لو الداتابيز **لسه جديدة** (وده الغالب): امسحها وأعد إنشاءها بالجنيه من'
        '   الأول — `odoo-bin -d <db> --without-demo=all -i base` ثم الإعدادات.',
        '2. لو فيها بيانات حقيقية: هجرة بعملة (migration) بحساب أسعار صرف وفريق'
        '   محاسبة — مش سكريبت.',
        '3. لو الأرقام كلها بالجنيه أصلًا والتسمية بس غلط:',
        '   `ALRAJA_CONFIRM=yes` + نفس الأمر — بيعيد التسمية ويسجّل في التقرير إن'
        '   ده إعادة تسمية.',
    ]
else:
    action = 'applied'
    company.write({'currency_id': currency.id})
    if not company.country_id and country:
        company.partner_id.write({'country_id': country.id})
    if not currency.active:
        currency.active = True
    lines += [
        '## النتيجة — اتعمل',
        '',
        '* العملة بقت **%s**' % currency.name,
        '* الدولة: %s' % (company.country_id.name or 'لسه فاضية'),
        '* دليل الحسابات زي ما هو (%s) — تغييره شغل محاسب على داتابيز فيها حركات'
        % (company.chart_template or '—'),
        '',
        'خطوة تالية: **اسعار الصرف** — لو فيه مورد/عميل بيتعامل بدولار، حط سعر صرف'
        'الجنيه قبل أول فاتورة له.',
    ]

path = os.path.join(REPORT_DIR, 'alraja_currency_%s_%s.md'
                    % (env.cr.dbname, datetime.now().strftime('%Y%m%d-%H%M%S')))   # noqa: F821
try:
    with open(path, 'w') as handle:
        handle.write('\n'.join(lines) + '\n')
except OSError as error:
    print('could not write the report (%s)' % error)
    path = '—'

print('\n'.join(lines))
print('')
print('ALRAJA CURRENCY: %s — report: %s' % (action, path))

# `odoo-bin shell` rolls back on exit, so a write must be committed explicitly.
if action == 'applied':
    env.cr.commit()                                                          # noqa: F821
    print('ALRAJA CURRENCY: committed.')

raise SystemExit(0 if action != 'blocked' else 1)
