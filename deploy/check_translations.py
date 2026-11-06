#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CareerBook deploy helper — will adding a language work?

The symptom
-----------
Settings → Translations → *Add Languages* (any ``lang_install``) died with

    File "/opt/odoo/odoo/tools/translate.py", line 767, in __iter__
        'res_id': int(line_number),
    ValueError: invalid literal for int() with base 10: ''

and the client showed it as a raw ``RPC_ERROR``. Nothing in that traceback points
at the culprit: the exception is raised while Odoo reads a **.po file of one
installed module**, and the file that breaks it is not named anywhere.

What Odoo's reader expects
--------------------------
``PoFileReader.__iter__`` (``odoo/tools/translate.py``) turns every reference of
an entry into a translation row, and for a ``code:`` reference it does

    int(line_number)

where ``line_number`` is what **polib** parsed after the last colon of the
reference. Odoo's own ``.po`` files always write ``code:addons/…/file.py:0``; a
reference without that suffix (``code:addons/…/menus.xml``) yields ``''`` and the
whole language install aborts. The same reader is used by
``CodeTranslations._read_code_translations_file``, i.e. by the web client's
translations — so the same file also breaks the Arabic interface.

It also does

    match = re.match(r"(module[s]?): (\\w+)", entry.comment)
    _, module = match.groups()

so an entry without its ``#. module: <name>`` comment raises ``AttributeError``
instead.

What is checked
---------------
1. every ``.po`` under ``custom_addons/**/i18n/`` parses (polib);
2. every entry carries ``#. module: <name>``;
3. every ``code:`` reference ends with a numeric line (``:0`` is what Odoo
   writes) and every reference is of a kind Odoo recognises
   (``model:``, ``model_terms:``, ``code:``, ``selection:``, ``constraint:``);
4. a ``code:`` reference that points at a **data file** (``…/views/*.xml``,
   ``…/report/*.xml``) is reported: those strings are database fields, imported
   as ``model:`` / ``model_terms:`` rows, not as code — that is why 27 menu
   labels were never translated;
5. ``%``-placeholders of a translation exist in its source string, and no
   ``msgid`` is duplicated in a file.

Usage::

    python3 deploy/check_translations.py          # every module in the repo
    python3 deploy/check_translations.py cb_analytics
"""

import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CUSTOM_ADDONS = os.path.join(ROOT, 'custom_addons')

MODULE_RE = re.compile(r"(module[s]?): (\w+)")
OCCURRENCE_RES = (
    re.compile(r'model:([\w.]+),([\w]+):([\w.]+)'),
    re.compile(r'model_terms:([\w.]+),([\w]+):([\w.]+)'),
    re.compile(r'code:([\w/.]+)'),
    re.compile(r'selection:([\w.]+),([\w]+)'),
    re.compile(r'sql_constraint:([\w.]+)'),
    re.compile(r'constraint:([\w.]+)'),
)
PLACEHOLDER = re.compile(r'%(?:\((\w+)\))?([sdifr])')


def placeholders(text):
    """Named and positional ``%`` placeholders of a message."""
    return {match.group(1) or match.group(2) for match in PLACEHOLDER.finditer(text)}


def check_file(path, module):
    """Problems that would break ``lang_install`` (errors) or a page (warnings)."""
    import polib

    errors, warnings = [], []
    po = polib.pofile(path)
    seen = {}

    for entry in po:
        if entry.obsolete or not entry.msgid:
            continue
        where = entry.msgid[:60].replace('\n', ' ')

        if not MODULE_RE.match(entry.comment or ''):
            errors.append(
                f'no "#. module: {module}" comment before {where!r} — Odoo does '
                f'`match.groups()` on it and raises AttributeError')

        for occurrence, line_number in entry.occurrences:
            if not any(pattern.match(occurrence) for pattern in OCCURRENCE_RES):
                warnings.append(f'unknown occurrence {occurrence!r} on {where!r}')
                continue
            if occurrence.startswith('code:') and not str(line_number).isdigit():
                errors.append(
                    f'code occurrence {occurrence!r} on {where!r} has no line '
                    f'number — Odoo does int("") and the language install dies '
                    f'(write {occurrence}:0)')
            # NB: polib keeps the line number apart from the reference, so the
            # occurrence itself ends with '.xml' whatever the suffix is.
            elif occurrence.startswith('code:') \
                    and '/xml/' not in occurrence and occurrence.endswith('.xml'):
                warnings.append(
                    f'{occurrence} on {where!r} points at a data file: those '
                    f'strings are imported as model:/model_terms: rows '
                    f'(model:ir.ui.menu,name:<xmlid>, '
                    f'model_terms:ir.ui.view,arch_db:<xmlid>), not as code')

        if entry.msgstr:
            missing = placeholders(entry.msgid) - placeholders(entry.msgstr)
            if missing:
                warnings.append(
                    f'{where!r}: the translation drops '
                    f'{", ".join(sorted(missing))}')

        key = (entry.msgctxt, entry.msgid)
        if key in seen:
            warnings.append(f'duplicated msgid {where!r}')
        seen[key] = True

    return errors, warnings


def po_files():
    """{module folder relative to its addons root: [.po files]} — recursive.

    Addons may sit directly under ``custom_addons/`` or inside a vendor folder
    (``custom_addons/<vendor>/<module>/i18n``), and Odoo loads both. The Alraja
    modules live in their own addons root, ``Ragaa Modules/`` — the folder name
    contains a space, which is why the addons path must be quoted — so both real
    folders are walked, and the folder name is stripped from each reference.
    """
    found = {}
    roots = [CUSTOM_ADDONS, os.path.join(ROOT, 'Ragaa Modules')]
    for root in roots:
        if not os.path.isdir(root):
            continue
        for path in glob.glob(os.path.join(root, '**', 'i18n', '*.po'),
                              recursive=True):
            module = os.path.dirname(os.path.dirname(
                os.path.relpath(path, root)))
            found.setdefault(module, []).append(path)
    return {module: sorted(files) for module, files in found.items()}


def main(argv):
    everything = po_files()
    modules = argv or sorted(everything)
    failures = 0
    total = 0
    for module in sorted(set(modules)):
        files = [path for path in everything.get(module, [])
                 if os.path.basename(os.path.dirname(os.path.dirname(path))) == module]
        if not files:
            print(f'  [..]   {module}: no .po file')
            continue
        for path in files:
            total += 1
            name = os.path.relpath(path, ROOT)
            try:
                errors, warnings = check_file(path, module)
            except Exception as error:            # noqa: BLE001 — report and go on
                print(f'  [FAIL] {name}: {type(error).__name__}: {error}')
                failures += 1
                continue
            if errors:
                failures += 1
                print(f'  [FAIL] {name}')
                for error in errors[:10]:
                    print(f'         · {error}')
                if len(errors) > 10:
                    print(f'         · … {len(errors) - 10} more')
            elif warnings:
                print(f'  [warn] {name}: {len(warnings)} warning(s)')
                for warning in warnings[:3]:
                    print(f'         · {warning}')
            else:
                print(f'  [OK]   {name}')

    print(f'\n{total} file(s) checked')
    print('result:', 'every file can be loaded' if not failures
          else f'{failures} file(s) would break "Add Languages"')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
