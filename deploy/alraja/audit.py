#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alraja on IR Server — audit (read only).

What it is
----------
A single script the server administrator runs on the customer's **production**
database before anything is touched. It writes nothing to the database: it reads
it and produces a report — a Markdown file plus a summary on stdout — so the
accountant and the developer argue about facts instead of screenshots.

How to run it
-------------
On the IR Server, from the Odoo root, with the modules of ``Ragaa Modules/``
present in the addons path (note the **quotes**: the folder name has a space)::

    odoo-bin shell -d <db> --no-http \
        --addons-path=odoo/addons,addons,custom_addons,"Ragaa Modules" \
        < deploy/alraja/audit.py

Options, through the environment::

    ALRAJA_COMPANY_ID=1          # which company, default: the first one
    ALRAJA_REPORT_DIR=/var/log   # where the .md lands, default: /tmp
    ALRAJA_QUIET=1               # only the summary

Exit code: 0 when the read succeeded. The report says what is missing; it is not
the script's job to be red because the customer's database is incomplete.
"""

import os
import sys
from datetime import datetime

try:
    env                                    # noqa: F821 — provided by `odoo-bin shell`
except NameError:                          # pragma: no cover - guard for direct use
    print('This script must be piped into `odoo-bin shell < deploy/alraja/audit.py`.')
    raise SystemExit(2)

REQUIRED_MODULES = [
    'base', 'account', 'l10n_eg', 'sale_management', 'purchase',
    'stock_account', 'point_of_sale',
    'cb_cheques', 'cb_b2b_flow', 'cb_pos_guard', 'cb_alraja_setup',
]

QUIET = os.environ.get('ALRAJA_QUIET') == '1'
REPORT_DIR = os.environ.get('ALRAJA_REPORT_DIR') or '/tmp'


def out(line=''):
    if not QUIET:
        print(line)


def company_of():
    company_id = os.environ.get('ALRAJA_COMPANY_ID')
    if company_id:
        return env['res.company'].browse(int(company_id)).exists()  # noqa: F821
    return env['res.company'].search([], limit=1, order='id')      # noqa: F821


def modules_state():
    rows = []
    for name in REQUIRED_MODULES:
        module = env['ir.module.module'].search([('name', '=', name)], limit=1)  # noqa: F821
        rows.append((name, module.state if module else 'not found'))
    return rows


def counts(company):
    scope = [('company_id', '=', company.id)]
    return [
        ('الحسابات', env['account.account'].search_count(scope)),
        ('اليوميات', env['account.journal'].search_count(scope)),
        ('مراكز التكلفة', env['account.analytic.account'].search_count([])),
        ('الحركات المحاسبية', env['account.move'].search_count(scope)),
        ('الأصناف', env['product.product'].search_count([('type', '=', 'product')])),
        ('العملاء/الموردين', env['res.partner'].search_count([
            '|', ('customer_rank', '>', 0), ('supplier_rank', '>', 0)])),
        ('المخازن', env['stock.warehouse'].search_count(scope)),
        ('نقاط البيع', env['pos.config'].search_count(scope)),
        ('المستخدمون', env['res.users'].search_count([('share', '=', False)])),
    ]


def main():
    company = company_of()
    if not company:
        print('No company found: is the database initialised?')
        raise SystemExit(1)

    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    dbname = env.cr.dbname                                        # noqa: F821
    path = os.path.join(REPORT_DIR, 'alraja_audit_%s_%s.md' % (dbname, stamp))

    lines = []
    lines.append('# تدقيق «الرجاء للمعدات» — %s' % dbname)
    lines.append('')
    lines.append('* التاريخ: %s' % datetime.now().strftime('%Y-%m-%d %H:%M'))
    lines.append('* الشركة: **%s** (id=%s)' % (company.name, company.id))
    lines.append('* الإصدار: %s' % env['ir.module.module'].search(      # noqa: F821
        [('name', '=', 'base')], limit=1).latest_version)
    lines.append('')

    lines.append('## الموديولات')
    lines.append('')
    lines.append('| الموديول | الحالة |')
    lines.append('| --- | --- |')
    missing_modules = []
    for name, state in modules_state():
        lines.append('| `%s` | %s |' % (name, state))
        if state != 'installed':
            missing_modules.append(name)
    lines.append('')

    lines.append('## بيانات الشركة')
    lines.append('')
    lines.append('| البند | القيمة |')
    lines.append('| --- | --- |')
    lines.append('| الاسم | %s |' % company.name)
    lines.append('| الرقم الضريبي | %s |' % (company.vat or '—'))
    lines.append('| العملة | %s |' % company.currency_id.name)
    lines.append('| الدولة | %s |' % (company.country_id.name or '—'))
    lines.append('| دليل الحسابات | %s |' % (company.chart_template or '—'))
    # In Odoo 17 the costing method lives on the product category, not on the
    # warehouse: the "All" category is the one every product inherits.
    category = env.ref('product.product_category_all', raise_if_not_found=False)   # noqa: F821
    cost_method = category.property_cost_method if category else False
    cost_labels = env['product.category']._fields['property_cost_method'].selection  # noqa: F821
    lines.append('| طريقة التكلفة (التصنيف العام) | %s |' % (
        dict(cost_labels).get(cost_method, '—')))
    lines.append('')

    lines.append('## الأرقام')
    lines.append('')
    lines.append('| البند | العدد |')
    lines.append('| --- | --- |')
    for label, value in counts(company):
        lines.append('| %s | %s |' % (label, value))
    lines.append('')

    checklist = []
    if 'cb_alraja_setup' in missing_modules:
        lines.append('## قائمة التهيئة')
        lines.append('')
        lines.append('موديول `cb_alraja_setup` مش مركّب، فقائمة البنود مش متاحة. '
                     'ركّبه الأول (من غير أي تعديل على البيانات) وبعدها أعد التدقيق.')
        lines.append('')
    else:
        wizard = env['cb.alraja.setup'].create({'company_id': company.id})  # noqa: F821
        wizard.action_audit()
        lines.append('## قائمة التهيئة (Audit)')
        lines.append('')
        lines.append('| البند | النوع | الحالة | التفصيل |')
        lines.append('| --- | --- | --- | --- |')
        status_labels = dict(wizard.line_ids._fields['status'].selection)
        for line in wizard.line_ids:
            checklist.append(line.status)
            lines.append('| %s | %s | %s | %s |' % (
                line.name, line.kind or '',
                status_labels.get(line.status, line.status),
                (line.detail or '').replace('\n', ' ').replace('|', '/')))
        lines.append('')
        # The wizard is a transient record; drop it so the production database
        # keeps nothing from an audit.
        wizard.unlink()

    ready = checklist.count('ok')
    missing = checklist.count('missing')
    manual = checklist.count('manual')

    summary = [
        'modules missing: %s' % (', '.join(missing_modules) or 'none'),
        'checklist: %s ready, %s missing, %s to do by hand' % (ready, missing, manual),
        'report: %s' % path,
    ]

    try:
        with open(path, 'w') as handle:
            handle.write('\n'.join(lines) + '\n')
    except OSError as error:
        print('could not write the report (%s); printing it instead:' % error)
        print('\n'.join(lines))
        return 0

    for line in lines:
        out(line)
    print('\n'.join(summary))
    return 0


raise SystemExit(main())
