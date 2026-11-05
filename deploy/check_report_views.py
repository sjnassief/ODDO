#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CareerBook deploy helper — can these inherited views still be loaded?

Why this exists
---------------
An inheriting view is only as good as its ``xpath``: Odoo resolves it when the
view is **read**, and a spec that cannot be located raises

    Element '<xpath expr="…">' cannot be located in parent view

which turns the report (or the whole Settings page) into an error page — at
runtime, in production, long after the deploy said "ok". There is no Postgres in
this repository, so nothing here can install the modules; this script replays the
inheritance by hand instead, exactly as ``odoo/tools/template_inheritance.py``
does it:

* ``locate_node`` returns the **first** match only (``nodes[0]``), which is the
  trap that made an earlier version of these views patch ``<form>`` instead of
  ``auth_signup_uninvited`` — one spec, one node;
* ``attributes`` sets/removes attributes, ``before``/``after`` insert siblings,
  ``inside`` appends children, ``replace`` removes the node.

What is checked
---------------
1. every ``<xpath>`` of ``careerbook_theme/views/report_invoice.xml`` and
   ``views/res_config_settings_views.xml`` is locatable in its parent arch, and
   the resulting view is what we expect (e.g. the discount column really reacts
   to ``cb_invoice_show_discount``);
2. every ``o.company_id.<field>`` / ``company.<field>`` the views read is a
   field this module defines (a typo there is a 500 at print time);
3. ``views/report_layouts.xml`` defines three layouts that print a body
   (``t-out="0"``), the address block, and a ``report.layout`` record each;
4. every data file of the module passes the **real** RelaxNG schema Odoo uses
   (``odoo/import_xml.rng``).

Usage::

    python3 deploy/check_report_views.py
"""

import glob
import os
import re
import sys

from lxml import etree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDONS = os.path.join(ROOT, 'addons')
THEME = os.path.join(ROOT, 'custom_addons', 'careerbook_theme')

#: (module file, record id, file with our specs)
TARGETS = [
    ('account/views/report_invoice.xml', 'report_invoice_document',
     'views/report_invoice.xml'),
    ('account/views/res_config_settings_views.xml', 'res_config_settings_view_form',
     'views/res_config_settings_views.xml'),
]

#: Data files validated against Odoo's own schema: (module folder, file).
SCHEMA_FILES = [
    ('careerbook_theme', 'views/report_layouts.xml'),
    ('careerbook_theme', 'views/report_invoice.xml'),
    ('careerbook_theme', 'views/res_config_settings_views.xml'),
    ('cb_dev_guard', 'views/res_config_settings_views.xml'),
    ('cb_dev_guard', 'security/cb_dev_guard_security.xml'),
]


def read_record(module_file, record_id):
    """Arch of ``<template id=…>`` / ``<record id=…>`` in a data file."""
    path = os.path.join(ADDONS, module_file)
    tree = etree.parse(path)
    for node in tree.getroot().iter('template', 'record'):
        if node.get('id') == record_id:
            if node.tag == 'template':
                # A <template> *is* its own arch (the loader serialises it).
                if node.get('inherit_id'):
                    return node
                wrapper = etree.Element('t')
                wrapper.extend(list(node))
                return wrapper
            for field in node.findall('field'):
                if field.get('name') in ('arch', 'arch_db'):
                    return field[0] if len(field) else None
    raise ValueError(f'{record_id} not found in {module_file}')


def locate(source, spec):
    """First node matched by ``spec`` — ``locate_node`` from Odoo."""
    expr = spec.get('expr')
    nodes = source.xpath(expr)
    return nodes[0] if nodes else None


def apply_specs(source, specs_tree, specs):
    """Apply the specs, recording what each one did (or failing)."""
    applied = []
    for spec in specs:
        if not isinstance(spec.tag, str):
            continue                  # a comment, skipped by Odoo's loader too
        node = locate(source, spec)
        label = etree.QName(spec).localname
        if node is None:
            raise ValueError(
                f'{label} expr="{spec.get("expr")}" cannot be located in the '
                f'parent view')
        position = spec.get('position', 'inside')
        if position == 'attributes':
            for attribute in spec:
                name = attribute.get('name')
                value = attribute.text or ''
                if value:
                    node.set(name, value)
                else:
                    node.attrib.pop(name, None)
            applied.append((label, spec.get('expr'), 'attributes',
                            node.tag, dict(node.attrib)))
        elif position == 'before':
            for child in spec:
                node.addprevious(child)
            applied.append((label, spec.get('expr'), 'before', node.tag, {}))
        elif position == 'after':
            anchor = node
            for child in spec:
                anchor.addnext(child)
                anchor = child
            applied.append((label, spec.get('expr'), 'after', node.tag, {}))
        elif position == 'inside':
            for child in spec:
                node.append(child)
            applied.append((label, spec.get('expr'), 'inside', node.tag, {}))
        elif position == 'replace':
            for child in spec:
                node.addprevious(child)
            node.getparent().remove(node)
            applied.append((label, spec.get('expr'), 'replace', node.tag, {}))
        else:
            raise ValueError(f'unknown position {position!r} on {label}')
    return applied


def our_specs(theme_file):
    """The specs and the parent of the single view declared in one of our files.

    Two spellings are valid Odoo and both are used here: a ``<record>`` with an
    ``<field name="arch">``, and the shorter ``<template inherit_id=…>``.
    """
    tree = etree.parse(os.path.join(THEME, theme_file))
    root = tree.getroot()
    record = root.find('.//record')
    if record is not None:
        arch = record.find("field[@name='arch']")
        return list(arch), record.find("field[@name='inherit_id']").get('ref')
    template = root.find('.//template')
    if template is None or not template.get('inherit_id'):
        raise ValueError(f'{theme_file}: no inherited view with an inherit_id')
    return list(template), template.get('inherit_id')


def check_targets():
    ok = True
    for module_file, record_id, theme_file in TARGETS:
        source = read_record(module_file, record_id)
        specs, parent = our_specs(theme_file)
        expected = 'account.' + record_id
        if parent != expected:
            print(f'  [FAIL] {theme_file}: inherit_id is {parent}, '
                  f'expected {expected}')
            ok = False
            continue
        try:
            applied = apply_specs(source, None, specs)
        except ValueError as error:
            print(f'  [FAIL] {theme_file}: {error}')
            ok = False
            continue
        print(f'  [OK]   {theme_file}: {len(applied)} spec(s) applied to '
              f'{module_file}#{record_id}')
        for label, expr, position, tag, attributes in applied:
            target = attributes.get('t-if') or attributes.get('t-value') or ''
            detail = f'{position} on <{tag}>' + (f' -> {target}' if target else '')
            print(f'         · {expr} : {detail}')
    return ok


FIELD_PATTERN = re.compile(r'\b(?:o\.company_id|company)\.(cb_[a-z_]+)')


def defined_company_fields():
    path = os.path.join(THEME, 'models', 'res_company.py')
    with open(path, encoding='utf-8') as handle:
        source = handle.read()
    return set(re.findall(r'^\s+(cb_[a-z_]+)\s*=\s*fields\.', source, re.M))


def check_fields():
    defined = defined_company_fields()
    ok = True
    for theme_file in ('views/report_invoice.xml', 'views/res_config_settings_views.xml',
                       'views/report_layouts.xml'):
        with open(os.path.join(THEME, theme_file), encoding='utf-8') as handle:
            used = set(FIELD_PATTERN.findall(handle.read()))
        missing = used - defined
        if missing:
            print(f'  [FAIL] {theme_file} reads undefined company field(s): '
                  f'{", ".join(sorted(missing))}')
            ok = False
        else:
            print(f'  [OK]   {theme_file}: {len(used)} company field(s) all defined')
    return ok


def check_layouts():
    path = os.path.join(THEME, 'views', 'report_layouts.xml')
    tree = etree.parse(path)
    templates = {node.get('id'): node for node in tree.getroot().iter('template')
                 if node.get('id')}
    layouts = [name for name in templates if name.startswith('external_layout_')]
    ok = True
    if len(layouts) != 3:
        print(f'  [FAIL] expected 3 layouts, found {len(layouts)}: {layouts}')
        ok = False
    for name in layouts:
        node = templates[name]
        serialised = etree.tostring(node, encoding='unicode')
        problems = []
        if 't-out="0"' not in serialised:
            problems.append('no <t t-out="0"/>: the report body would be empty')
        if 'web.address_layout' not in serialised:
            problems.append('no web.address_layout call')
        # `class` may be written by `t-attf-class` (it carries the company id).
        if not node.xpath('.//*[contains(@class, "footer") '
                          'or contains(@t-attf-class, "footer")]'):
            problems.append('no footer block')
        if problems:
            print(f'  [FAIL] {name}: ' + '; '.join(problems))
            ok = False
        else:
            print(f'  [OK]   {name}: header, address, body, footer')
    records = tree.getroot().findall(".//record[@model='report.layout']")
    if len(records) != len(layouts):
        print(f'  [FAIL] {len(records)} report.layout record(s) for '
              f'{len(layouts)} layout(s)')
        ok = False
    else:
        print(f'  [OK]   {len(records)} report.layout record(s)')
    return ok


def check_schema():
    schema_path = os.path.join(ROOT, 'odoo', 'import_xml.rng')
    relaxng = etree.RelaxNG(etree.parse(schema_path))
    ok = True
    for module, theme_file in SCHEMA_FILES:
        document = etree.parse(os.path.join(
            ROOT, 'custom_addons', module, theme_file))
        if relaxng.validate(document):
            print(f'  [OK]   {module}/{theme_file}: valid against import_xml.rng')
        else:
            print(f'  [FAIL] {module}/{theme_file}: {relaxng.error_log.last_error}')
            ok = False
    return ok


INTERPOLATION = ('{{', '#{')


def check_qweb_attributes():
    """`t-att-X` takes a Python expression; `{{ }}` / `#{}` only work in `t-attf-X`.

    ``t-att-style="border-left: 5px solid {{ company.primary_color }};"`` makes
    QWeb compile the CSS as Python, and the document dies with

        SyntaxError: invalid decimal literal
        Template: careerbook_theme.external_layout_cb_sidebar

    — which is how 17.0.1.2.0 broke *Configure your document layout*, and the PDF
    of every report, for every company. It also refuses a **border** in the
    inline style of the ``article`` element: in a PDF that border runs straight
    through the totals, which is what the layouts looked like.
    """
    ok = True
    scanned = 0
    # Every template of every module we own: the same mistake can be made in a
    # landing page or a dashboard template and would be just as fatal.
    for path in sorted(glob.glob(os.path.join(
            ROOT, 'custom_addons', '**', '*.xml'), recursive=True)):
        try:
            tree = etree.parse(path)
        except etree.XMLSyntaxError:
            continue
        scanned += 1
        problems = []
        for element in tree.getroot().iter():
            if not isinstance(element.tag, str):
                continue
            for attribute, value in element.attrib.items():
                if not isinstance(attribute, str) or not isinstance(value, str):
                    continue
                if attribute.startswith('t-attf-'):
                    continue
                if attribute.startswith('t-att-') and \
                        any(token in value for token in INTERPOLATION):
                    problems.append(
                        f'{attribute}="{value[:60]}" — use t-attf-'
                        f'{attribute[len("t-att-"):]} for #{{}}/{{{{ }}}}')
                if 'article' in (element.get('class') or '') and \
                        attribute.endswith('style') and 'border' in value:
                    problems.append(
                        f'a border in the style of the article element '
                        f'({value[:60]}) runs through the totals in the PDF')
        if problems:
            ok = False
            print(f'  [FAIL] {os.path.relpath(path, ROOT)}')
            for problem in problems[:8]:
                print(f'         · {problem}')
    if ok:
        print(f'  [OK]   {scanned} data file(s): every t-att-* attribute is a '
              f'Python expression')
    return ok


#: `ir_qweb._compile_directive_field` refuses these: a widget renders markup
#: *inside* the node, and the HTML parser would not accept `td > td`.
WIDGET_FORBIDDEN_TAGS = frozenset((
    'table', 'tbody', 'thead', 'tfoot', 'tr', 'td',
    'li', 'ul', 'ol', 'dl', 'dt', 'dd',
))


def check_field_widgets():
    """`t-field` on a table cell / list item crashes the whole template.

        AssertionError: QWeb widgets do not work correctly on 'td' elements
        Template: careerbook_theme.external_layout_cb_compact
        Path: /t/div[3]/table/tr/td[1]
        Node: <td class="cb_footer_text" t-field="company.report_footer"/>

    17.0.1.2.1 shipped exactly that one line, and the Footer of the Compact
    layout - i.e. every invoice PDF of every company using it - stopped
    rendering. The fix is always to move the widget one node deeper:

        <td class="cb_footer_text"><span t-field="company.report_footer"/></td>

    Odoo's own assert lives in `odoo/addons/base/models/ir_qweb.py`
    (`_compile_directive_field`); this keeps the two in sync.
    """
    ok = True
    scanned = 0
    for path in sorted(glob.glob(os.path.join(
            ROOT, 'custom_addons', '**', '*.xml'), recursive=True)):
        try:
            tree = etree.parse(path)
        except etree.XMLSyntaxError:
            continue
        scanned += 1
        problems = []
        for element in tree.getroot().iter():
            if not isinstance(element.tag, str):
                continue
            if 't-field' not in element.attrib:
                continue
            tag = element.tag.split('}')[-1].lower()
            if tag in WIDGET_FORBIDDEN_TAGS:
                problems.append(
                    f'<{tag} t-field="{element.get("t-field")}"> — QWeb '
                    f'widgets cannot render on a {tag}; wrap it in a '
                    f'<span t-field="..."/> inside the cell')
            elif tag == 't':
                problems.append(
                    f'<t t-field="{element.get("t-field")}"> — t-field needs a '
                    f'real HTML node, not a <t>')
        if problems:
            ok = False
            print(f'  [FAIL] {os.path.relpath(path, ROOT)}')
            for problem in problems[:8]:
                print(f'         · {problem}')
    if ok:
        print(f'  [OK]   {scanned} data file(s): no t-field on a table/list '
              f'element')
    return ok


def main():
    sections = [
        ('inheritance specs', check_targets),
        ('company fields', check_fields),
        ('document layouts', check_layouts),
        ('qweb attributes', check_qweb_attributes),
        ('field widgets', check_field_widgets),
        ('data file schema', check_schema),
    ]
    failures = 0
    for title, function in sections:
        print(f'\n{title}')
        try:
            passed = function()
        except Exception as error:                # noqa: BLE001 — report and go on
            print(f'  [FAIL] {type(error).__name__}: {error}')
            passed = False
        failures += 0 if passed else 1
    print('\nresult:', 'all checks pass' if not failures
          else f'{failures} section(s) failed')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
