#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Build /opt/odoo/lean_addons — a symlink tree containing ONLY the addons
# listed in deploy/lean-addons.txt plus every transitive dependency.
#
# Run at image build time. Keeps the addons path small so Odoo's registry
# (and therefore its memory footprint) stays as low as possible.
# ---------------------------------------------------------------------------
set -euo pipefail

SRC="${1:-/opt/odoo/addons}"
CORE="${2:-/opt/odoo/odoo/addons}"
CUSTOM="${3:-/opt/odoo/custom_addons}"
LIST="${4:-/opt/odoo/deploy/lean-addons.txt}"
OUT="${5:-/opt/odoo/lean_addons}"

mkdir -p "$OUT"

python3 - "$SRC" "$CORE" "$CUSTOM" "$LIST" "$OUT" <<'PY'
import ast, os, sys, pathlib

src, core, custom, list_file, out = sys.argv[1:6]
search_dirs = [d for d in (src, core, custom) if os.path.isdir(d)]

def find(mod):
    """Locate a module folder across all search dirs."""
    for d in search_dirs:
        p = os.path.join(d, mod)
        if os.path.isdir(p) and (
            os.path.exists(os.path.join(p, "__manifest__.py"))
            or os.path.exists(os.path.join(p, "__openerp__.py"))
        ):
            return p
    return None

def deps(path):
    """Read `depends` out of a manifest without importing it."""
    for name in ("__manifest__.py", "__openerp__.py"):
        f = os.path.join(path, name)
        if os.path.exists(f):
            try:
                data = ast.literal_eval(open(f, encoding="utf-8").read())
                return list(data.get("depends", []))
            except Exception:
                return []
    return []

# seed list from the txt file (ignore comments/blanks)
wanted = []
for line in open(list_file, encoding="utf-8"):
    line = line.split("#", 1)[0].strip()
    if line:
        wanted.append(line)

# always include everything in custom_addons
if os.path.isdir(custom):
    for e in os.listdir(custom):
        if find(e):
            wanted.append(e)

# resolve transitive dependencies
resolved, stack, missing = set(), list(wanted), set()
while stack:
    mod = stack.pop()
    if mod in resolved:
        continue
    p = find(mod)
    if not p:
        missing.add(mod)
        continue
    resolved.add(mod)
    stack.extend(deps(p))

# symlink the winners into the lean tree
made = 0
for mod in sorted(resolved):
    p = find(mod)
    # custom_addons stays on its own path entry; don't duplicate it
    if p.startswith(custom):
        continue
    link = os.path.join(out, mod)
    if not os.path.exists(link):
        os.symlink(p, link)
        made += 1

total = sum(len(os.listdir(d)) for d in search_dirs)
print(f">> lean addons: {made} linked ({len(resolved)} resolved) out of ~{total} available")
if missing:
    print(f">> WARNING: could not find: {', '.join(sorted(missing))}")
PY
