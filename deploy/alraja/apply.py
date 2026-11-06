#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alraja on IR Server — apply (idempotent).

What it is
----------
The write side of ``audit.py``: it runs ``cb_alraja_setup``'s *Apply* on the
production database — creating **only what is missing** (journals, the two
analytic activities, the B2B sub-location, the POS, the analytic distribution by
journal) and storing the ids in ``ir_config_parameter``.

It is safe to run twice: the second run reports everything as ready and creates
nothing. It never changes the company currency, never reloads the chart of
accounts, never touches the costing method and never uninstalls a module — those
four are printed at the end as *to do by hand*.

How to run it
-------------
::

    # 1. audit first, always
    odoo-bin shell -d <db> --no-http \
        --addons-path=odoo/addons,addons,custom_addons,"Ragaa Modules" \
        < deploy/alraja/audit.py

    # 2. back up the database, then apply
    odoo-bin shell -d <db> --no-http \
        --addons-path=odoo/addons,addons,custom_addons,"Ragaa Modules" \
        < deploy/alraja/apply.py

Environment::

    ALRAJA_COMPANY_ID=1            # default: the first company
    ALRAJA_DRY_RUN=1               # audit only, write nothing
    ALRAJA_REPORT_DIR=/var/log     # default: /tmp

Exit codes: 0 = applied (or dry run) · 1 = something needs a human · 2 = wrong
installation (module missing).
"""

import os
import sys
from datetime import datetime

try:
    env                                    # noqa: F821 — provided by `odoo-bin shell`
except NameError:                          # pragma: no cover
    print('This script must be piped into `odoo-bin shell < deploy/alraja/apply.py`.')
    raise SystemExit(2)

DRY_RUN = os.environ.get('ALRAJA_DRY_RUN') == '1'
REPORT_DIR = os.environ.get('ALRAJA_REPORT_DIR') or '/tmp'


def fail(message):
    print('ALRAJA APPLY: ' + message)
    raise SystemExit(2)


module = env['ir.module.module'].search(                    # noqa: F821
    [('name', '=', 'cb_alraja_setup')], limit=1)
if not module or module.state != 'installed':
    fail('cb_alraja_setup is not installed. Install it first:\n'
         '  odoo-bin -d <db> --addons-path=...,"Ragaa Modules" -i cb_alraja_setup')

company_id = os.environ.get('ALRAJA_COMPANY_ID')
company = (env['res.company'].browse(int(company_id)).exists()   # noqa: F821
           if company_id else
           env['res.company'].search([], limit=1, order='id'))   # noqa: F821
if not company:
    fail('no company found')

stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
path = os.path.join(REPORT_DIR, 'alraja_apply_%s_%s.md' % (env.cr.dbname, stamp))  # noqa: F821

wizard = env['cb.alraja.setup'].create({'company_id': company.id})   # noqa: F821
if DRY_RUN:
    wizard.action_audit()
else:
    wizard.action_apply()

labels = dict(wizard.line_ids._fields['status'].selection)
rows = [(line.name, line.kind, labels.get(line.status, line.status), line.detail or '')
        for line in wizard.line_ids]
created = [row for row in rows if row[2] == labels['created']]
problems = [row for row in rows if row[2] in (labels['missing'], labels['warning'])]
manual = [row for row in rows if row[2] == labels['manual']]

lines = [
    '# تطبيق تهيئة «الرجاء للمعدات» — %s' % env.cr.dbname,          # noqa: F821
    '',
    '* التاريخ: %s' % datetime.now().strftime('%Y-%m-%d %H:%M'),
    '* الشركة: **%s** (id=%s)' % (company.name, company.id),
    '* الوضع: %s' % ('**تجربة بدون كتابة** (ALRAJA_DRY_RUN=1)' if DRY_RUN else 'تطبيق فعلي'),
    '',
    '## اللي اتعمل (%s)' % len(created),
    '',
]
if created:
    lines += ['| البند | النوع | التفصيل |', '| --- | --- | --- |']
    lines += ['| %s | %s | %s |' % (name, kind, detail) for name, kind, _, detail in created]
else:
    lines.append('مفيش حاجة جديدة — الداتابيز كانت مكتملة.')

lines += ['', '## اللي محتاج تدخل بشري (%s)' % len(manual), '']
if manual:
    lines += ['| البند | المطلوب |', '| --- | --- |']
    lines += ['| %s | %s |' % (name, detail) for name, _, _, detail in manual]
else:
    lines.append('مفيش.')

if problems:
    lines += ['', '## تحذيرات (%s)' % len(problems), '']
    lines += ['| البند | الحالة | التفصيل |', '| --- | --- | --- |']
    lines += ['| %s | %s | %s |' % (name, status, detail) for name, _, status, detail in problems]

lines += [
    '',
    '## الإعدادات اللي اتخزنت',
    '',
]
for key in ('cb_b2b_flow.analytic_b2c_id', 'cb_b2b_flow.analytic_b2b_id',
            'cb_b2b_flow.source_location_id', 'cb_b2b_flow.dest_location_id',
            'cb_b2b_flow.bank_b2c_journal_id', 'cb_b2b_flow.bank_b2b_journal_id',
            'cb_b2b_flow.markup', 'cb_b2b_flow.mode'):
    value = env['ir.config_parameter'].sudo().get_param(key, '—')   # noqa: F821
    lines.append('* `%s` = %s' % (key, value))

wizard.unlink()

try:
    with open(path, 'w') as handle:
        handle.write('\n'.join(lines) + '\n')
    written = True
except OSError as error:
    print('could not write the report (%s):' % error)
    written = False

print('\n'.join(lines))
print('')
print('ALRAJA APPLY: %s created, %s to do by hand, %s warnings — report: %s' % (
    len(created), len(manual), len(problems), path if written else 'not written'))

# `odoo-bin shell` rolls the transaction back on exit (odoo/cli/shell.py:127), so
# a script piped into it must commit explicitly — otherwise the report would
# describe a configuration that was never saved.
if DRY_RUN:
    env.cr.rollback()                                          # noqa: F821
    print('ALRAJA APPLY: dry run, nothing was written to the database.')
else:
    env.cr.commit()                                            # noqa: F821
    print('ALRAJA APPLY: committed.')

raise SystemExit(0 if not problems else 1)
