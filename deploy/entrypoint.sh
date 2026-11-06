#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Odoo 19 (CareerBook branding) entrypoint — Railway / Render / any Docker host
#
# Reads the platform's PORT + DATABASE_URL and translates them into Odoo flags.
# Tuned for LOW MEMORY so it fits the smallest possible plan.
#
# Boot sequence (each step survives an OOM kill / restart):
#   0. a tiny placeholder web server grabs $PORT immediately, so the platform
#      healthcheck passes from second one (no 502 / "crashed" while we work)
#   1. wait for Postgres, fix the db role if the platform gave us 'postgres'
#   2. install the MISSING modules to completion (no HTTP) — resumable
#   3. release $PORT and exec the real Odoo server on it
# ---------------------------------------------------------------------------
set -euo pipefail

PORT="${PORT:-8069}"
DATA_DIR="${ODOO_DATA_DIR:-/var/lib/odoo}"
PLACEHOLDER_PID=""

# --- addons path ------------------------------------------------------------
# LEAN mode keeps only the modules we actually need on the addons path.
# Fewer addons scanned  ->  smaller registry  ->  noticeably less RAM.
if [[ "${ODOO_LEAN:-1}" == "1" && -d /opt/odoo/lean_addons ]]; then
  ADDONS="${ODOO_ADDONS_PATH:-/opt/odoo/lean_addons,/opt/odoo/odoo/addons,/opt/odoo/custom_addons}"
  echo ">> LEAN addons mode (set ODOO_LEAN=0 for the full 576-addon path)"
else
  ADDONS="${ODOO_ADDONS_PATH:-/opt/odoo/addons,/opt/odoo/odoo/addons,/opt/odoo/custom_addons}"
  echo ">> FULL addons mode"
fi

# --- parse DATABASE_URL -----------------------------------------------------
# Railway/Render inject: postgres://user:pass@host:port/dbname
if [[ -n "${DATABASE_URL:-}" ]]; then
  proto_removed="${DATABASE_URL#*://}"
  creds="${proto_removed%%@*}"
  hostpart="${proto_removed#*@}"

  DB_USER="${creds%%:*}"
  DB_PASSWORD="${creds#*:}"

  hostport="${hostpart%%/*}"
  DB_NAME="${hostpart#*/}"
  DB_NAME="${DB_NAME%%\?*}"

  DB_HOST="${hostport%%:*}"
  if [[ "$hostport" == *:* ]]; then DB_PORT="${hostport##*:}"; else DB_PORT=5432; fi

  DB_PASSWORD="$(python3 -c 'import sys,urllib.parse;print(urllib.parse.unquote(sys.argv[1]))' "$DB_PASSWORD")"
else
  DB_HOST="${PGHOST:-${DB_HOST:-localhost}}"
  DB_PORT="${PGPORT:-${DB_PORT:-5432}}"
  DB_USER="${PGUSER:-${DB_USER:-odoo}}"
  DB_PASSWORD="${PGPASSWORD:-${DB_PASSWORD:-odoo}}"
  DB_NAME="${PGDATABASE:-${DB_NAME:-odoo}}"
fi

mkdir -p "$DATA_DIR/filestore" "$DATA_DIR/sessions"

# --- is the data dir actually persistent? -----------------------------------
# ir_attachment keeps its row in Postgres and its bytes under $DATA_DIR/filestore.
# Without a mounted volume the container starts with an EMPTY filestore while
# the rows survive, and Odoo answers 500 for every /web/image and every
# /web/assets request (missing file) — an unstyled, logo-less site. Detect it
# here so the cause is in the log instead of a mystery.
if [[ "$(stat -c '%d' "$DATA_DIR" 2>/dev/null)" == "$(stat -c '%d' / 2>/dev/null)" ]]; then
  echo ">> !! $DATA_DIR is NOT on a separate volume — its contents are lost on"
  echo ">> !! every deploy (uploads, favicon, logo, compiled assets)."
  echo ">> !! Pass 1.4 (below) repairs the consequence automatically: attachment"
  echo ">> !! rows whose file is gone are deleted, so /web/image and the CSS"
  echo ">> !! bundles rebuild instead of answering 500. Uploaded files themselves"
  echo ">> !! still do not survive a *deploy* — only a Volume does that."
  echo ">> !! Mount a Railway Volume / Render Disk at $DATA_DIR (or set"
  echo ">> !! ODOO_DATA_DIR to the mounted path) to keep them."
  echo ">> !! See deploy/README-RAILWAY.md."
fi

# --- placeholder web server (closes the 502 window) -------------------------
# The platform healthchecks $PORT from the moment the container starts, but
# Odoo only binds it after the (possibly long) module install. Until then this
# stand-in serves a friendly "starting…" page on every path — including the
# healthcheck path — so the deployment is never marked crashed and the install
# is never interrupted half-way through.
start_placeholder() {
  if [[ -n "$PLACEHOLDER_PID" ]]; then return; fi
  python3 /opt/odoo/deploy/installing_placeholder.py "$PORT" &
  PLACEHOLDER_PID=$!
  echo ">> placeholder 'starting' page is holding port ${PORT} (pid ${PLACEHOLDER_PID})"
}
stop_placeholder() {
  if [[ -n "${PLACEHOLDER_PID:-}" ]]; then
    kill "$PLACEHOLDER_PID" 2>/dev/null || true
    wait "$PLACEHOLDER_PID" 2>/dev/null || true
    PLACEHOLDER_PID=""
    sleep 1   # let the socket fully release before Odoo binds it
  fi
}
trap stop_placeholder EXIT

start_placeholder

echo ">> Odoo starting | port=${PORT} | db=${DB_NAME}@${DB_HOST}:${DB_PORT}"

# --- wait for postgres ------------------------------------------------------
for i in $(seq 1 30); do
  if PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" \
       -d "$DB_NAME" -c 'select 1' >/dev/null 2>&1; then
    echo ">> Postgres is ready."
    break
  fi
  echo ">> Waiting for Postgres ($i/30)..."
  sleep 2
done

# --- never run Odoo as the 'postgres' superuser -----------------------------
# odoo/cli/server.py::check_postgres_user() does:
#     if (config['db_user'] or os.environ.get('PGUSER')) == 'postgres': sys.exit(1)
# Railway's managed Postgres hands us exactly that user, so Odoo aborts on boot
# and the container restarts forever. Provision a dedicated 'odoo' role the
# first time round, hand it the database, and connect as that instead.
ODOO_ROLE="${ODOO_DB_ROLE:-odoo}"

psql_super() {
  PGPASSWORD="$DB_PASSWORD" psql -v ON_ERROR_STOP=1 -X -q \
    -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" "$@"
}

if [[ "$DB_USER" == "postgres" ]]; then
  echo ">> db user is 'postgres' (Odoo refuses it) -> switching to role '${ODOO_ROLE}'"

  # Reuse the superuser's password for the new role so we don't have to invent
  # (and persist) a secret. Single quotes are doubled for safe SQL literals.
  ODOO_ROLE_PASSWORD="${ODOO_DB_ROLE_PASSWORD:-$DB_PASSWORD}"
  esc_pwd="${ODOO_ROLE_PASSWORD//\'/\'\'}"
  esc_role="${ODOO_ROLE//\"/\"\"}"

  # Idempotent: create the role, or refresh its password if a previous deploy
  # already made it. CREATEDB is needed by Odoo for db management operations.
  psql_super <<SQL
DO \$do\$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${ODOO_ROLE//\'/\'\'}') THEN
    ALTER ROLE "${esc_role}" WITH LOGIN CREATEDB PASSWORD '${esc_pwd}';
  ELSE
    CREATE ROLE "${esc_role}" WITH LOGIN CREATEDB PASSWORD '${esc_pwd}';
  END IF;
END
\$do\$;
SQL

  # Hand over the database + public schema so Odoo can create its tables.
  psql_super -c "ALTER DATABASE \"${DB_NAME//\"/\"\"}\" OWNER TO \"${esc_role}\";"
  psql_super -c "ALTER SCHEMA public OWNER TO \"${esc_role}\";"
  psql_super -c "GRANT ALL ON SCHEMA public TO \"${esc_role}\";"
  psql_super -c "GRANT ALL PRIVILEGES ON DATABASE \"${DB_NAME//\"/\"\"}\" TO \"${esc_role}\";"

  # Re-own anything a previous (superuser) boot already created in 'public'.
  # NB: a plain "REASSIGN OWNED BY postgres" can't be used here - postgres also
  # owns the system catalogs, which Postgres refuses to hand over.
  psql_super <<SQL
DO \$do\$
DECLARE
  obj record;
BEGIN
  FOR obj IN
    SELECT c.relname, c.relkind
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public' AND c.relkind IN ('r','p','v','m','S','f')
  LOOP
    EXECUTE format(
      CASE obj.relkind
        WHEN 'S' THEN 'ALTER SEQUENCE public.%I OWNER TO %I'
        WHEN 'v' THEN 'ALTER VIEW public.%I OWNER TO %I'
        WHEN 'm' THEN 'ALTER MATERIALIZED VIEW public.%I OWNER TO %I'
        WHEN 'f' THEN 'ALTER FOREIGN TABLE public.%I OWNER TO %I'
        ELSE 'ALTER TABLE public.%I OWNER TO %I'
      END, obj.relname, '${ODOO_ROLE//\'/\'\'}');
  END LOOP;
END
\$do\$;
SQL

  DB_USER="$ODOO_ROLE"
  DB_PASSWORD="$ODOO_ROLE_PASSWORD"
  echo ">> now connecting as '${DB_USER}'"
fi

# check_postgres_user() also reads PGUSER straight from the environment, so a
# stray PGUSER=postgres aborts the boot even though --db_user says otherwise.
# Everything Odoo needs is passed explicitly on the command line.
unset PGUSER PGPASSWORD PGDATABASE PGHOST PGPORT

# --- which modules still need installing? -----------------------------------
# The naive "does ir_module_module exist?" check breaks when the container is
# killed mid-install: the table exists, so the next boot skips the install and
# happily serves a half-initialised database (crash loop). Instead we compare
# every requested module against its actual state and install only the ones
# that are not 'installed' yet — an interrupted install simply resumes.
#
# This default is intentionally MINIMAL: adding a module to
# deploy/lean-addons.txt only puts it on the addons PATH (visible in
# Settings > Apps) — it does NOT install it. To bulk-install extra apps on a
# brand-new database, set ODOO_INIT_MODULES to a comma list, e.g.:
#   ODOO_INIT_MODULES=base,web,careerbook_theme,crm,sale_management,account,stock,mrp,hr,hr_timesheet
# Helpdesk and Field Service are included in the production image and remain
# independently installable from Settings > Apps. Existing installations are
# upgraded below so menus archived by an earlier excluded build return.
INIT_MODULES="${ODOO_INIT_MODULES:-base,web,careerbook_theme}"

psql_odoo() {
  PGPASSWORD="$DB_PASSWORD" psql -X -q -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" "$@"
}

MODULE_SQL_LIST="$(python3 - "$INIT_MODULES" <<'PY'
import sys
mods = [m.strip() for m in sys.argv[1].split(',') if m.strip()]
print(','.join("'%s'" % m.replace("'", "''") for m in mods))
PY
)"

INSTALLED_CSV=""
for attempt in 1 2 3; do
  if INSTALLED_CSV="$(psql_odoo -tAc \
    "SELECT COALESCE(string_agg(name, ',' ORDER BY name), '') FROM ir_module_module WHERE name IN (${MODULE_SQL_LIST}) AND state = 'installed'" \
    2>/dev/null)"; then
    break
  fi
  # Distinguish "table missing" (fresh db -> install right away) from
  # "db unreachable" (transient -> worth retrying).
  if psql_odoo -tAc "SELECT 1" >/dev/null 2>&1; then
    echo ">> fresh database (no module table yet)."
    INSTALLED_CSV=""
    break
  fi
  INSTALLED_CSV=""
  echo ">> database not reachable yet (attempt ${attempt}/3)..."
  sleep 5
done

MISSING_MODULES="$(python3 - "$INIT_MODULES" "${INSTALLED_CSV:-}" <<'PY'
import sys
wanted = [m.strip() for m in sys.argv[1].split(',') if m.strip()]
have = {m.strip() for m in sys.argv[2].split(',') if m.strip()}
print(','.join(m for m in wanted if m not in have))
PY
)"

INIT_FLAGS=()
PASS1_KIND="none"
if [[ -n "$MISSING_MODULES" ]]; then
  echo ">> database needs modules: ${MISSING_MODULES}"
  INIT_FLAGS+=(-i "$MISSING_MODULES" --without-demo="${ODOO_WITHOUT_DEMO:-all}")
  PASS1_KIND="install"
fi

# --- keep already-installed modules in sync with the deployed code ---------
# Every deploy ships the whole repository, but Odoo only re-applies a
# module's XML data (views, actions, asset lists, module category...) when
# that module is explicitly updated. Databases created by an older deploy
# therefore keep serving stale records forever, which is exactly how the
# CareerBook branding on /web/login vanished in the field: the module was
# still filed under the "Theme" category in the database, so the Website
# app stripped every CareerBook stylesheet from the login page, and the
# pre-PR#13 login views kept lingering on top.
#
# To make deployments self-healing, the CareerBook modules and the deployed
# Helpdesk/Field Service modules are updated on every boot by default (other
# third-party addons are deliberately left out). Override with
# ODOO_UPDATE_MODULES="a,b,c"; set it to "none" to opt out entirely.
DEFAULT_UPDATE_MODULES="careerbook_theme,careerbook_theme_pos,careerbook_theme_website,cb_landing,cb_dashboard,cb_dev_guard,cb_no_chatbot,cb_backup,cb_stock_guard,cb_stock_guard_pos,cb_pos_offline,cb_whatsapp,cb_whatsapp_sales,cb_whatsapp_helpdesk,cb_alraja_setup,cb_cheques,cb_b2b_flow,cb_pos_guard,helpdesk_mgmt,base_territory,fieldservice,fieldservice_stock,fieldservice_sale,fieldservice_account,fieldservice_maintenance"
UPDATE_MODULES="${ODOO_UPDATE_MODULES:-$DEFAULT_UPDATE_MODULES}"
case "$UPDATE_MODULES" in
  none|NONE|off|OFF|false|FALSE|0) UPDATE_MODULES="" ;;
esac

if [[ -n "$UPDATE_MODULES" ]]; then
  # Only update modules that are actually installed, so databases where
  # e.g. careerbook_theme_website never existed stay quiet.
  UPDATE_SQL_LIST="$(python3 - "$UPDATE_MODULES" <<'PY'
import sys
mods = [m.strip() for m in sys.argv[1].split(',') if m.strip()]
print(','.join("'%s'" % m.replace("'", "''") for m in mods))
PY
)"
  INSTALLED_UPDATES="$(psql_odoo -tAc \
    "SELECT COALESCE(string_agg(name, ',' ORDER BY name), '') FROM ir_module_module WHERE name IN (${UPDATE_SQL_LIST}) AND state = 'installed'" \
    2>/dev/null || true)"
  if [[ -n "${INSTALLED_UPDATES//,/}" ]]; then
    UPDATE_MODULES="$INSTALLED_UPDATES"
    echo ">> updating modules to match the deployed code: ${UPDATE_MODULES}"
    INIT_FLAGS+=(-u "$UPDATE_MODULES")
    if [[ "$PASS1_KIND" == "none" ]]; then
      PASS1_KIND="update"
    fi
  else
    echo ">> no installed modules to update (fresh database or opt-out)."
  fi
fi

# --- config file (admin_passwd has no CLI flag) -----------------------------
CONF_FILE=/tmp/odoo.conf
cat > "$CONF_FILE" <<EOF
[options]
admin_passwd = ${ODOO_ADMIN_PASSWD:-please-change-me}
list_db = False
EOF

# --- shared Odoo flags ------------------------------------------------------
# workers=0  -> single threaded process (multi-process mode costs 300-500MB
#               per extra worker, which is the #1 cause of surprise bills).
COMMON_FLAGS=(
  -c "$CONF_FILE"
  --db_host="${DB_HOST}"
  --db_port="${DB_PORT}"
  --db_user="${DB_USER}"
  --db_password="${DB_PASSWORD}"
  --database="${DB_NAME}"
  --db-filter="^${DB_NAME}$"
  --no-database-list
  --data-dir="${DATA_DIR}"
  --addons-path="${ADDONS}"
  --db_maxconn="${ODOO_DB_MAXCONN:-8}"
  --limit-time-cpu="${ODOO_LIMIT_TIME_CPU:-600}"
  --limit-time-real="${ODOO_LIMIT_TIME_REAL:-1200}"
  --log-level="${ODOO_LOG_LEVEL:-info}"
)

# --- pass 1: install / update modules, then exit ----------------------------
# Installing base+web+theme takes several minutes during which the placeholder
# answers the platform healthcheck (see above). It runs without an HTTP
# listener and is wrapped in a timeout, so even if it is killed half-way the
# next boot resumes exactly where it left off.
#
# Failure policy: a failed INSTALL exits 1 so the platform restarts and
# retries (a half-installed database is unusable anyway). A failed UPDATE
# only logs loudly and serves on: Odoo rolls the failed module back to its
# previous working state, so taking the whole site down for a stale record
# would be worse.
if [[ ${#INIT_FLAGS[@]} -gt 0 ]]; then
  echo ">> Pass 1/2: installing/updating modules (no real HTTP yet)..."
  if ! timeout -k 30 "${ODOO_INIT_TIMEOUT:-2700}" python3 /opt/odoo/odoo-bin \
      "${COMMON_FLAGS[@]}" \
      --no-http \
      --max-cron-threads=0 \
      --stop-after-init \
      "${INIT_FLAGS[@]}"; then
    if [[ "$PASS1_KIND" == "update" ]]; then
      echo ">> !! Pass 1/2 UPDATE FAILED — serving with the previous module state. Check the logs above; the next deploy retries the update."
    else
      echo ">> Pass 1/2 FAILED - exiting so the platform restarts and retries the install."
      exit 1
    fi
  else
    echo ">> Pass 1/2 finished OK."
  fi
else
  echo ">> Database already initialised -> skipping install pass."
fi

# --- pass 1.5: asset health check -------------------------------------------
# A stylesheet that fails to compile, or a bundle whose module is not loaded
# in this database, renders the page completely unstyled while the browser
# shows *no* error (Odoo serves a 200 stub) — or, when the bundle resolves
# empty, an "AssetsLoadingError" for /web/assets/<version>/<bundle>.min.css.
# Both live in the database state, not in the repo, so the only way to know is
# to build the bundles here and print the compiler error.
#
# Runs after a module install/update (the moment assets can break), or when
# ODOO_ASSET_CHECK=1 forces it. Never blocks the boot: a failure is logged and
# the server starts with whatever it has.
#
#   ODOO_ASSET_CHECK=0   skip it entirely
#   ODOO_ASSET_CHECK=1   always run it, even when nothing was updated
#   ODOO_ASSET_CHECK_TIMEOUT  seconds (default 600)
# --- pass 1.4: filestore health ---------------------------------------------
# Deletes the attachment rows whose file is missing (a wiped data dir), so the
# compiled assets are rebuilt instead of answering 500. See
# deploy/filestore_check.py for what is deleted and what is only reported.
if [[ "${ODOO_FILESTORE_CHECK:-auto}" != "0" ]]; then
  echo ">> Pass 1.4: checking the filestore against ir_attachment..."
  # PYTHONPATH: the helper sits in /opt/odoo/deploy and `import odoo` needs the
  # directory above it. Without this the check died with
  # "ModuleNotFoundError: No module named 'odoo'" on every single boot and the
  # dead attachments were never cleaned up.
  if ! timeout -k 10 "${ODOO_FILESTORE_CHECK_TIMEOUT:-300}" \
      env PYTHONPATH="/opt/odoo${PYTHONPATH:+:$PYTHONPATH}" \
      python3 /opt/odoo/deploy/filestore_check.py \
      "${COMMON_FLAGS[@]}"; then
    echo ">> !! filestore check could not run (see above)."
  fi
else
  echo ">> filestore check skipped (ODOO_FILESTORE_CHECK=0)"
fi

if [[ "${ODOO_ASSET_CHECK:-auto}" != "0" && ( "${ODOO_ASSET_CHECK:-auto}" == "1" || "$PASS1_KIND" != "none" ) ]]; then
  echo ">> Pass 1.5: checking that the CSS bundles still compile..."
  if ! timeout -k 15 "${ODOO_ASSET_CHECK_TIMEOUT:-600}" \
      env PYTHONPATH="/opt/odoo${PYTHONPATH:+:$PYTHONPATH}" \
      python3 /opt/odoo/deploy/asset_check.py \
      "${COMMON_FLAGS[@]}"; then
    echo ">> !! asset check could not run to completion (see above). The site"
    echo ">> !! keeps serving; run it again with ODOO_ASSET_CHECK=1 to inspect."
  fi
else
  echo ">> asset check skipped (ODOO_ASSET_CHECK=${ODOO_ASSET_CHECK:-auto}, pass1=${PASS1_KIND})"
fi

# --- pass 2: serve ----------------------------------------------------------
stop_placeholder   # free $PORT for the real server
echo ">> Pass 2/2: starting Odoo HTTP server on 0.0.0.0:${PORT}"
exec python3 /opt/odoo/odoo-bin \
  "${COMMON_FLAGS[@]}" \
  --http-interface=0.0.0.0 \
  --http-port="${PORT}" \
  --proxy-mode \
  --workers="${ODOO_WORKERS:-0}" \
  --max-cron-threads="${ODOO_CRON_THREADS:-1}" \
  --limit-memory-soft="${ODOO_LIMIT_MEM_SOFT:-0}" \
  --limit-memory-hard="${ODOO_LIMIT_MEM_HARD:-0}"
