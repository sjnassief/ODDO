#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Build /opt/odoo/lean_addons — a symlink tree containing ONLY the addons
# listed in deploy/lean-addons.txt plus every transitive dependency, excluding
# modules named in deploy/excluded-addons.txt.
#
# Run at image build time. Keeps the addons path small so Odoo's registry
# (and therefore its memory footprint) stays as low as possible. The exclusion
# list is a legal deployment control for AGPL-3 modules; it complements the
# Docker build-context exclusions in .dockerignore.
# ---------------------------------------------------------------------------
set -euo pipefail

SRC="${1:-/opt/odoo/addons}"
CORE="${2:-/opt/odoo/odoo/addons}"
CUSTOM="${3:-/opt/odoo/custom_addons}"
LIST="${4:-/opt/odoo/deploy/lean-addons.txt}"
OUT="${5:-/opt/odoo/lean_addons}"
EXCLUDED="${6:-/opt/odoo/deploy/excluded-addons.txt}"

mkdir -p "$OUT"

python3 - "$SRC" "$CORE" "$CUSTOM" "$LIST" "$OUT" "$EXCLUDED" <<'PY'
import ast
import os
import sys

src, core, custom, list_file, out, excluded_file = sys.argv[1:7]
search_dirs = [d for d in (src, core, custom) if os.path.isdir(d)]


def find(mod):
    """Locate a module folder across all search dirs."""
    for directory in search_dirs:
        path = os.path.join(directory, mod)
        if os.path.isdir(path) and (
            os.path.exists(os.path.join(path, "__manifest__.py"))
            or os.path.exists(os.path.join(path, "__openerp__.py"))
        ):
            return path
    return None


def deps(path):
    """Read `depends` out of a manifest without importing it."""
    for name in ("__manifest__.py", "__openerp__.py"):
        manifest = os.path.join(path, name)
        if os.path.exists(manifest):
            try:
                data = ast.literal_eval(open(manifest, encoding="utf-8").read())
                return list(data.get("depends", []))
            except Exception:
                return []
    return []


def names_from(path):
    """Read one technical module name per line, ignoring comments and blanks."""
    if not os.path.exists(path):
        return set()
    names = set()
    for line in open(path, encoding="utf-8"):
        line = line.split("#", 1)[0].strip()
        if line:
            names.add(line)
    return names


excluded = names_from(excluded_file)

# Seed the allow-list from deploy/lean-addons.txt.
wanted = list(names_from(list_file) - excluded)

# Include all authored custom modules except explicitly excluded modules.
# Production Docker builds also omit excluded folders via .dockerignore;
# retaining this check keeps the policy effective in custom build contexts too.
if os.path.isdir(custom):
    for entry in os.listdir(custom):
        if entry not in excluded and find(entry):
            wanted.append(entry)

# Resolve transitive dependencies, without allowing an excluded module back in.
resolved, stack, missing = set(), list(wanted), set()
while stack:
    mod = stack.pop()
    if mod in excluded or mod in resolved:
        continue
    path = find(mod)
    if not path:
        missing.add(mod)
        continue
    resolved.add(mod)
    stack.extend(deps(path))

# Symlink the winners into the lean tree.
made = 0
for mod in sorted(resolved):
    path = find(mod)
    # custom_addons stays on its own path entry; don't duplicate it.
    if path.startswith(custom):
        continue
    link = os.path.join(out, mod)
    if not os.path.exists(link):
        os.symlink(path, link)
        made += 1

total = sum(len(os.listdir(directory)) for directory in search_dirs)
print(f">> lean addons: {made} linked ({len(resolved)} resolved) out of ~{total} available")
if excluded:
    print(f">> excluded addons: {', '.join(sorted(excluded))}")
if missing:
    print(f">> WARNING: could not find: {', '.join(sorted(missing))}")
PY
