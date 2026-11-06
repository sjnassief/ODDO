#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alraja — تحويل عملة الشركة للجنيه من غير شِل على السيرفر.

نفس فكرة `currency_egp.py` بس بيتكلم مع السيرفر بالـ JSON-RPC بدل ما يشتغل جواه،
فبيتنفّذ من جهازك على أي أودو مستضاف.

::

    python3 deploy/alraja/currency_egp_rpc.py \\
        --url https://odoo16.shadyjad.com --db <الداتابيز> \\
        --login me@shadyjad.com --password '...'

بيرفض التحويل لو فيه قيود مسجّلة (لأن أودو بيخزّن المبالغ بعملة الشركة، فالتحويل
ساعتها إعادة تسمية أرقام). لو متأكد إن الأرقام بالجنيه أصلًا: زود `--confirm`.
`--dry-run` بيقول اللي هيعمله من غير ما يكتب.
"""

import argparse
import os
import sys

from users_rpc import call, connect


def main(argv=None):
    parser = argparse.ArgumentParser(description='Switch the company currency to EGP.')
    parser.add_argument('--url', default=os.environ.get('ALRAJA_URL'))
    parser.add_argument('--db', default=os.environ.get('ALRAJA_DB'))
    parser.add_argument('--login', default=os.environ.get('ALRAJA_LOGIN'))
    parser.add_argument('--password', default=os.environ.get('ALRAJA_PASSWORD'))
    parser.add_argument('--company-id', type=int, default=None)
    parser.add_argument('--confirm', action='store_true',
                        default=os.environ.get('ALRAJA_CONFIRM') == 'yes')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)

    missing = [flag for flag, value in (('--url', args.url), ('--db', args.db),
                                        ('--login', args.login), ('--password', args.password))
               if not value]
    if missing:
        parser.error('محتاج: %s' % ', '.join(missing))

    uid, models = connect(args.url, args.db, args.login, args.password)
    call_kw = lambda model, method, *a, **k: call(models, args.db, uid, args.password,
                                                  model, method, *a, **k)   # noqa: E731

    if args.company_id:
        company_ids = [args.company_id]
    else:
        company_ids = call_kw('res.company', 'search', [], limit=1)
    if not company_ids:
        raise SystemExit('مفيش شركة في الداتابيز.')
    company = call_kw('res.company', 'read', company_ids,
                      ['name', 'currency_id', 'country_id', 'chart_template'])[0]

    egp = call_kw('res.currency', 'search', [('name', '=', 'EGP')], limit=1,
                  context={'active_test': False})
    if not egp:
        raise SystemExit('عملة EGP مش موجودة في الداتابيز — الداتابيز مش متهيّئة صح؟')

    moves = call_kw('account.move', 'search_count', [('company_id', '=', company['id'])])
    posted = call_kw('account.move', 'search_count',
                     [('company_id', '=', company['id']), ('state', '=', 'posted')])

    print('# عملة الشركة — %s' % args.db)
    print('')
    print('* الشركة: **%s** (id=%s)' % (company['name'], company['id']))
    print('* العملة الحالية: **%s**' % (company['currency_id'][1]
                                        if company['currency_id'] else '—'))
    print('* دليل الحسابات: %s' % (company['chart_template'] or '—'))
    print('* حركات محاسبية: %s (منها %s مسجّلة)' % (moves, posted))
    print('')

    current_id = company['currency_id'][0] if company['currency_id'] else None
    if current_id == egp[0]:
        print('العملة جنيه مصري بالفعل — مفيش حاجة اتعملت.')
        return 0
    if posted and not args.confirm:
        print('## متوقف')
        print('')
        print('الشركة فيها **%s قيد مسجّل** — تغيير العملة هنا بيعيد تسمية الأرقام '
              'مش بيحوّلها.' % posted)
        print('لو الداتابيز لسه جديدة: امسحها وأعد إنشاءها بالجنيه. '
              'ولو الأرقام بالجنيه والتسمية بس غلط: زود `--confirm`.')
        return 1

    if args.dry_run:
        print('dry-run: هتتحول العملة لـ EGP (مفيش كتابة).')
        return 0

    call_kw('res.company', 'write', company_ids, {'currency_id': egp[0]})
    print('## اتعمل')
    print('')
    print('* العملة بقت **EGP**')
    if not company['country_id']:
        egypt = call_kw('ir.model.data', 'search',
                        [('module', '=', 'base'), ('name', '=', 'eg'),
                         ('model', '=', 'res.country')], limit=1)
        if egypt:
            record = call_kw('ir.model.data', 'read', egypt, ['res_id'])[0]
            partner_ids = call_kw('res.company', 'read', company_ids, ['partner_id'])[0]
            if partner_ids['partner_id']:
                call_kw('res.partner', 'write', [partner_ids['partner_id'][0]],
                        {'country_id': record['res_id']})
                print('* الدولة بقت مصر')
    print('')
    print('ALRAJA CURRENCY: applied.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
