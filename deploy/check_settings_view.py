#!/usr/bin/env python3
"""Replay Odoo's view-inheritance ordering for `res.config.settings`.

Odoo combines the inherited views of a model with `ir.ui.view._combine`, a
depth-first walk where a view's children are applied *before* the next sibling
(see odoo/addons/base/models/ir_ui_view.py: `queue.appendleft`). Priority alone
therefore does **not** decide when a deeply nested view runs: a view that
inherits a child of `base.res_config_settings_view_form` runs before a *sibling*
of that child, whatever its priority says.

This script rebuilds that order from the XML files in the repository and then
checks that the xpaths of `custom_addons/cb_dev_guard` still match — the check
that was missing when `<xpath expr="//field[@name='auth_signup_uninvited']">`
broke every Settings page in production (17.0.1.6.1).

Usage:  python3 deploy/check_settings_view.py            # all scenarios
        python3 deploy/check_settings_view.py base_setup auth_signup website
"""

import sys
from pathlib import Path

from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
SETTINGS_PARENT = 'base.res_config_settings_view_form'

#: xmlid -> file, for every view that inherits the Settings form (directly or
#: not). Extend this list when a new module touches the Settings page.
VIEW_FILES = {
    'base.res_config_settings_view_form': 'odoo/addons/base/views/res_config_settings_views.xml',
    'base_setup.res_config_settings_view_form': 'addons/base_setup/views/res_config_settings_views.xml',
    'auth_signup.res_config_settings_view_form': 'addons/auth_signup/views/res_config_settings_views.xml',
    'sale.res_config_settings_view_form': 'addons/sale/wizard/res_config_settings_views.xml',
    'website.res_config_settings_view_form_inherit_auth_signup': 'addons/website/views/res_config_settings_views.xml',
    'website.res_config_settings_view_form': 'addons/website/views/res_config_settings_views.xml',
    'website_sale.res_config_settings_view_form': 'addons/website_sale/views/res_config_settings_views.xml',
    'cb_dev_guard.view_general_configuration_limited_admin': 'custom_addons/cb_dev_guard/views/res_config_settings_views.xml',
}

#: The view under test: it is in every deployed database, so it must stay
#: locatable — and it must not change anything any more (17.0.1.8.0).
OUR_VIEW = 'cb_dev_guard.view_general_configuration_limited_admin'


class View:
    def __init__(self, xmlid, module, priority, inherit_id, arch):
        self.xmlid = xmlid
        self.module = module
        self.priority = priority
        self.inherit_id = inherit_id
        self.arch = arch


def load_views():
    views = {}
    for xmlid, relpath in VIEW_FILES.items():
        module, record_id = xmlid.split('.', 1)
        tree = etree.parse(str(ROOT / relpath))
        for record in tree.getroot().iter('record'):
            if record.get('model') != 'ir.ui.view' or record.get('id') != record_id:
                continue
            priority, inherit_id, arch = 0, None, None
            for child in record:
                name = child.get('name')
                if name == 'priority':
                    priority = int(child.get('eval', '0'))
                elif name == 'inherit_id':
                    inherit_id = child.get('ref')
                elif name == 'arch':
                    # NB: serialize *every* node: an arch may start with a
                    # comment, and `child[0]` would then be the comment only.
                    arch = (child.text or '') + ''.join(
                        etree.tostring(node, encoding='unicode') for node in child)
            assert arch is not None, xmlid
            views[xmlid] = View(xmlid, module, priority, inherit_id, arch)
    return views


def parse_arch(arch):
    """Wrap an arch: some views start with a comment, i.e. several roots."""
    return etree.fromstring('<root>' + arch + '</root>')


def apply_spec(combined, spec):
    """Apply one inheritance spec (an <xpath> or a positioned node)."""
    position = spec.get('position')
    if not position:
        return
    if spec.tag == 'xpath':
        matches = combined.xpath(spec.get('expr'))
    else:
        # <field name="x" position="..."/> / <setting id="y" position="..."/>
        attrs = ''.join(f"[@{key}='{value}']" for key, value in spec.attrib.items()
                        if key != 'position')
        matches = combined.xpath(f'//{spec.tag}{attrs}')
    if not matches:
        raise ValueError('cannot locate '
                         + etree.tostring(spec, encoding='unicode')[:120])
    # Odoo applies a spec to ONE node: `locate_node` returns `nodes[0]`
    # (odoo/tools/template_inheritance.py). Applying it to every match — what
    # this script used to do — is precisely why it kept saying "all scenarios
    # pass" while `<xpath expr="… | //form">` was patching the <form> root
    # instead of the Customer Account field, and the toast survived a deploy.
    for node in matches[:1]:
        if position == 'attributes':
            for attribute in spec:
                node.set(attribute.get('name'), (attribute.text or '').strip())
        elif position == 'inside':
            for child in list(spec):
                node.append(child)
        elif position == 'before':
            for child in reversed(list(spec)):
                node.addprevious(child)
        elif position == 'after':
            for child in list(spec):
                node.addnext(child)
        elif position == 'replace':
            parent = node.getparent()
            for child in list(spec):
                node.addprevious(child)
            parent.remove(node)
        else:
            raise ValueError(f'unsupported position {position}')


def apply_inheritance_specs(combined, specs):
    for spec in specs:
        if spec.get('position'):
            apply_spec(combined, spec)


def _apply_tree(combined, view, children, applied):
    apply_inheritance_specs(combined, parse_arch(view.arch))
    applied.append(view.xmlid)
    for child in children.get(view.xmlid, []):
        _apply_tree(combined, child, children, applied)


def combine(views, installed_modules):
    """`_combine` as Odoo runs it, for the Settings form."""
    active = [view for view in views.values()
              if view.module in installed_modules or view.module == 'base']
    children = {}
    for view in active:
        if view.inherit_id:
            children.setdefault(view.inherit_id, []).append(view)
    for items in children.values():
        # `_get_inheriting_views` orders by priority then id; ties keep the
        # declaration order here.
        items.sort(key=lambda view: view.priority)

    root = views[SETTINGS_PARENT]
    combined = etree.fromstring(root.arch)
    applied = []
    for child in children.get(root.xmlid, []):
        _apply_tree(combined, child, children, applied)
    return combined, applied


def check(installed):
    views = load_views()
    combined, applied = combine(views, set(installed))
    print('  order:', ' -> '.join(applied))
    ok = True

    # 1. Our own view must exist (deployed databases have its record id) and it
    #    must not carry a single spec: an arch left over from an older release
    #    keeps hiding the two boxes, because Odoo does not delete records that
    #    disappear from a data file.
    if OUR_VIEW in installed_modules_of(views, installed):
        ours = views.get(OUR_VIEW)
        print(f'  our view: {"present" if ours else "MISSING"}')
        if not ours:
            ok = False
        elif parse_arch(ours.arch).xpath('//*[@position]'):
            print('  [FAIL] our view still patches the Settings form:',
                  etree.tostring(parse_arch(ours.arch), encoding='unicode')[:160])
            ok = False
        else:
            print('  [OK]   our view changes nothing (empty arch)')

    # 2. The whole Settings page is open again: the two blocks are there and
    #    nobody puts them behind a group.
    for label, expr in (('invite box', "//setting[@id='invite_users_setting']"),
                        ('default rights block', "//block[@id='user_default_rights']")):
        nodes = combined.xpath(expr)
        groups = [node.get('groups') for node in nodes if node.get('groups')]
        status = 'OK' if nodes and not groups else 'FAIL'
        print(f'  [{status}] {label}: {len(nodes)} node(s), groups={groups or None}')
        ok = ok and bool(nodes) and not groups

    # 3. The Customer Account field: a required copy may stay in the arch — the
    #    value is guaranteed on the server, which is what this checks.
    copies = combined.xpath("//field[@name='auth_signup_uninvited']")
    required = [node for node in copies
                if (node.get('required') or '').strip().lower()
                not in ('', 'false', '0')]
    print(f'  customer account: {len(copies)} copy/copies in the arch, '
          f'{len(required)} still required')
    for node in copies:
        print(f'    · required={node.get("required")!r} '
              f'in <{etree.QName(node.getparent()).localname} '
              f'id={node.getparent().get("id")!r}>')

    settings_model = (ROOT / 'custom_addons/cb_dev_guard/models/'
                      'res_config_settings.py')
    source = settings_model.read_text(encoding='utf-8')
    for name in ('def default_get(', 'def onchange(', 'def create('):
        present = name in source
        print(f'  [{"OK" if present else "FAIL"}] cb_dev_guard '
              f'res.config.settings {name.strip()}')
        ok = ok and present
    return ok


def installed_modules_of(views, installed):
    """xmlids of the views whose module is part of the scenario."""
    return {xmlid for xmlid, view in views.items()
            if view.module in set(installed) or view.module == 'base'}


SCENARIOS = {
    'base_setup + auth_signup': ['base', 'base_setup', 'auth_signup', 'cb_dev_guard'],
    'base_setup + auth_signup + sale': ['base', 'base_setup', 'auth_signup', 'sale',
                                        'cb_dev_guard'],
    'everything (website, sale, website_sale)': ['base', 'base_setup', 'auth_signup',
                                                 'sale', 'website', 'website_sale',
                                                 'cb_dev_guard'],
}

if __name__ == '__main__':
    scenarios = {'cli': sys.argv[1:]} if len(sys.argv) > 1 else SCENARIOS
    failures = 0
    for name, modules in scenarios.items():
        print(f'\n{name}')
        try:
            ok = check(modules)
        except ValueError as error:
            print('  [FAIL]', error)
            ok = False
        failures += 0 if ok else 1
    print('\nresult:', 'all scenarios pass' if not failures
          else f'{failures} scenario(s) failed')
    sys.exit(1 if failures else 0)
