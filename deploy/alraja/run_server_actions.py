# -*- coding: utf-8 -*-
"""Runs the deploy/alraja/server_actions files the way the web client does.

The point is not to re-test the business logic (demo.py already does that in
shell); it is to prove that each file survives `safe_eval`: no `import`, no
`__name__`, no `with`, none of the constructor helpers a shell script takes for
granted. So every file is created as a real ``ir.actions.server`` record and
executed through ``run()``, exactly like the "Run" button does.
"""

import os
import sys

try:
    env
except NameError:                       # pragma: no cover
    print('pipe me into odoo-bin shell')
    raise SystemExit(2)

HERE = 'deploy/alraja/server_actions'
FILES = sorted(name for name in os.listdir(HERE) if name.endswith('.py'))
ONLY = [part for part in (os.environ.get('ALRAJA_SA_ONLY') or '').split(',') if part]

# Run as a normal administrator, not as OdooBot: ACLs and record rules must be
# exercised the way they are in the browser.
Admin = env.ref('base.user_admin')
env = env(user=Admin)
model_id = env['ir.model']._get_id('res.partner')

for name in FILES:
    if ONLY and not any(part in name for part in ONLY):
        continue
    path = os.path.join(HERE, name)
    with open(path, encoding='utf-8') as handle:
        code = handle.read()
    action = env['ir.actions.server'].create({
        'name': 'alraja-test %s' % name,
        'model_id': model_id,
        'state': 'code',
        'code': code,
    })
    try:
        result = action.run()
        message = ''
        if isinstance(result, dict):
            message = result.get('params', {}).get('message', '')
        print('[ok]   %-26s %s' % (name, message.replace('<br/>', ' | ')
                                   .replace('<b>', '').replace('</b>', '')))
        env.cr.commit()
    except Exception as error:                                  # noqa: BLE001
        env.cr.rollback()
        print('[FAIL] %-26s %s: %s' % (name, type(error).__name__, error))
        if os.environ.get('ALRAJA_SA_TRACE') == '1':
            import traceback
            traceback.print_exc()
        if os.environ.get('ALRAJA_SA_STOP') == '1':
            break
    finally:
        env.invalidate_all()

print('DONE')
