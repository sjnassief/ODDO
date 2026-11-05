#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CareerBook deploy helper — do the CSS bundles the site needs actually build?

Why this exists
---------------
An Odoo page comes out unstyled in exactly two ways, and both look identical
in a browser (plain HTML: no colours, no layout, blue underlined links):

1. **The bundle does not compile.** libsass aborts on the first error (an
   undefined ``$variable``, a missing partial, a failed RTL pass) and
   ``AssetsBundle.css()`` swallows it: Odoo then serves a stub containing only
   ``body::before { content: "A css error occured ..." }``. Status 200, no
   error in the browser console — the page is simply naked.

2. **The bundle is empty for this database.** Bundle contents are read from
   the manifests of the modules loaded in the current registry
   (``ir.asset._get_installed_addons_list`` → ``registry._init_modules``), and
   the Website app removes every module filed under the "Theme" category from
   website-scoped bundles unless it is that site's ``theme_id``
   (``website/models/ir_asset.py::_get_active_addons_list``). When the module
   is missing from one of those lists, its stylesheets disappear from the
   bundle and ``/web/assets/<version>/<bundle>.min.css`` answers **404**,
   which the web client reports as ``AssetsLoadingError``.

Neither case leaves a trace in the repository: both depend on *this* database's
module states and website settings. So this script boots the registry exactly
like the server does, builds every bundle the site depends on — for every
website, LTR and RTL — and prints the compiler error, the missing module or the
empty bundle. A broken stylesheet then becomes one grep in the deploy log.

It only *reads* configuration: the one thing it writes is the compiled asset
attachments, which Odoo would regenerate on the first page view anyway. It
never blocks the boot.

Usage (same flags as ``odoo-bin``)::

    python3 deploy/asset_check.py -c /tmp/odoo.conf --db_host=... \\
        --db_port=5432 --db_user=... --db_password=... --database=mydb \\
        --addons-path=/opt/odoo/lean_addons,/opt/odoo/odoo/addons

The exit code is always 0; read the ``>> asset check:`` lines.
"""

import os
import sys

# `import odoo` below needs the directory that *contains* the `odoo` package
# on sys.path. The image copies the sources to /opt/odoo, so the parent of this
# script's directory is that directory — but Python only adds the script's own
# directory (/opt/odoo/deploy), which is why every boot logged
#
#     ModuleNotFoundError: No module named 'odoo'
#
# and the two checks below never ran in production. Fixed here *and* in the
# entrypoint (PYTHONPATH=/opt/odoo), so the script also works when run by hand.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import odoo
from odoo import api, SUPERUSER_ID
from odoo.tools import config

#: Bundles the CareerBook back office and the public pages depend on.
BUNDLES = (
    'web.assets_frontend',                  # /web/login, portal, public pages
    'web.assets_backend',                   # the back office
    'web.assets_web',                       # the web client entry point
    'web_editor.backend_assets_wysiwyg',    # Preferences → signature, HTML fields
    'cb_landing.assets_landing',            # the public landing page
)

#: Modules whose manifests carry the CareerBook stylesheets.
CRITICAL_MODULES = (
    'web',
    'web_editor',
    'careerbook_theme',
    'careerbook_theme_website',
    'cb_landing',
)


def log(message):
    print(message, flush=True)


def _category_path(category):
    """'Theme / Backend' style path for an ``ir.module.category`` record."""
    names = []
    while category:
        names.append(category.name or '')
        category = category.parent_id
    return ' / '.join(reversed(names))


def _check_modules(env, loaded):
    """Report modules that exist here but whose stylesheets cannot be used."""
    problems = 0
    IrModule = env['ir.module.module'].sudo()
    theme_ids = set(IrModule.search(IrModule.get_themes_domain()).ids)

    for name in CRITICAL_MODULES:
        module = IrModule.search([('name', '=', name)], limit=1)
        if not module:
            log('>> asset check: --   %-24s not in this database (never '
                'installed)' % name)
            continue
        if module.state == 'uninstalled':
            log('>> asset check: --   %-24s not installed' % name)
            continue

        flags = []
        if module.state != 'installed':
            flags.append('state=%s (stuck? a failed update leaves it here)'
                         % module.state)
        if name not in loaded:
            flags.append('NOT LOADED in this registry -> its stylesheets are '
                         'dropped from every bundle')
        if module.id in theme_ids:
            flags.append('filed under the %r category -> the Website app '
                         'strips its assets unless it is the site theme_id'
                         % _category_path(module.category_id))

        if flags:
            problems += 1
            log('>> asset check: FAIL %-24s %s' % (name, ' · '.join(flags)))
        else:
            log('>> asset check: ok   %-24s installed and loaded' % name)
    return problems


def _check_bundles(env, website_ids):
    """Compile every bundle, in a plain scope and in each website scope."""
    problems = 0
    scopes = [None] + list(website_ids)
    for bundle_name in BUNDLES:
        for website_id in scopes:
            for rtl in (False, True):
                label = bundle_name
                if website_id:
                    label += ' @website#%s' % website_id
                if rtl:
                    label += ' [RTL]'
                params = {'website_id': website_id} if website_id else None
                try:
                    bundle = env['ir.qweb']._get_asset_bundle(
                        bundle_name, css=True, js=False, rtl=rtl,
                        assets_params=params)
                    count = len(bundle.stylesheets)
                    if not count:
                        problems += 1
                        log('>> asset check: FAIL %-52s no stylesheet at all '
                            '-> Odoo answers 404 for this .css '
                            '(AssetsLoadingError in the browser)'
                            % label)
                        continue
                    # force a real compile instead of reusing a cached attachment
                    bundle.css()
                    if bundle.css_errors:
                        problems += 1
                        log('>> asset check: FAIL %-52s %d stylesheets, '
                            'compile failed -> Odoo serves the "A css error '
                            'occured" stub' % (label, count))
                        for error in bundle.css_errors:
                            for line in str(error).splitlines()[:40]:
                                log('      | %s' % line)
                    else:
                        log('>> asset check: ok   %-52s %d stylesheets'
                            % (label, count))
                except Exception as error:                  # noqa: BLE001
                    problems += 1
                    log('>> asset check: FAIL %-52s %r' % (label, error))
    return problems


def _website_ids(env):
    if 'website' not in env:
        return []
    Website = env['website'].sudo()
    websites = Website.search([])
    for website in websites:
        log('>> asset check: website #%s %r (theme_id=%s)'
            % (website.id, website.name,
               website.theme_id.name or 'none'))
    return websites.ids


def main(argv):
    config.parse_config(argv)
    db_name = (config['db_name'] or '').split(',')[0].strip()
    if not db_name:
        log('>> asset check: no --database given, skipped')
        return 0

    registry = odoo.registry(db_name)
    loaded = set(registry._init_modules)

    with registry.cursor() as cr:
        env = api.Environment(cr, SUPERUSER_ID, {})
        problems = _check_modules(env, loaded)
        problems += _check_bundles(env, _website_ids(env))
        # keep the freshly compiled attachments so the first visitor of the
        # deploy does not have to wait for them
        cr.commit()

    if problems:
        log('>> asset check: %d problem(s) — see the FAIL lines above. A '
            'bundle that fails to compile, or resolves empty, renders every '
            'page that uses it without any stylesheet.' % problems)
    else:
        log('>> asset check: every bundle compiles (all websites, LTR and '
            'RTL)')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
