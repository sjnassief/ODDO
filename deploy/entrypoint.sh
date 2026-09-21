#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Odoo 17 (CareerBook) entrypoint — Railway / Render / any Docker host
#
# Reads the platform's PORT + DATABASE_URL and translates them into Odoo flags.
# Tuned for LOW MEMORY so it fits the smallest possible plan.
# ---------------------------------------------------------------------------
set -euo pipefail

PORT="${PORT:-8069}"
DATA_DIR="${ODOO_DATA_DIR:-/var/lib/odoo}"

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

# --- first boot: install modules automatically ------------------------------
INIT_FLAGS=()
TABLE_COUNT="$(PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" \
  -d "$DB_NAME" -tAc "select count(*) from information_schema.tables where table_name='ir_module_module'" 2>/dev/null || echo 0)"

if [[ "$TABLE_COUNT" == "0" ]]; then
  echo ">> Empty database -> installing: ${ODOO_INIT_MODULES:-base,web,careerbook_theme}"
  INIT_FLAGS+=(-i "${ODOO_INIT_MODULES:-base,web,careerbook_theme}" --without-demo="${ODOO_WITHOUT_DEMO:-all}")
elif [[ -n "${ODOO_UPDATE_MODULES:-}" ]]; then
  echo ">> Updating modules: ${ODOO_UPDATE_MODULES}"
  INIT_FLAGS+=(-u "${ODOO_UPDATE_MODULES}")
fi

# --- config file (admin_passwd has no CLI flag) -----------------------------
CONF_FILE=/tmp/odoo.conf
cat > "$CONF_FILE" <<EOF
[options]
admin_passwd = ${ODOO_ADMIN_PASSWD:-please-change-me}
list_db = False
EOF

# --- low-memory tuning ------------------------------------------------------
# workers=0  -> single threaded process (multi-process mode costs 300-500MB
#               per extra worker, which is the #1 cause of surprise bills).
exec python3 /opt/odoo/odoo-bin \
  -c "$CONF_FILE" \
  --http-interface=0.0.0.0 \
  --http-port="${PORT}" \
  --db_host="${DB_HOST}" \
  --db_port="${DB_PORT}" \
  --db_user="${DB_USER}" \
  --db_password="${DB_PASSWORD}" \
  --database="${DB_NAME}" \
  --db-filter="^${DB_NAME}$" \
  --no-database-list \
  --data-dir="${DATA_DIR}" \
  --addons-path="${ADDONS}" \
  --proxy-mode \
  --workers="${ODOO_WORKERS:-0}" \
  --max-cron-threads="${ODOO_CRON_THREADS:-1}" \
  --db_maxconn="${ODOO_DB_MAXCONN:-8}" \
  --limit-memory-soft="${ODOO_LIMIT_MEM_SOFT:-0}" \
  --limit-memory-hard="${ODOO_LIMIT_MEM_HARD:-0}" \
  --limit-time-cpu="${ODOO_LIMIT_TIME_CPU:-600}" \
  --limit-time-real="${ODOO_LIMIT_TIME_REAL:-1200}" \
  --log-level="${ODOO_LOG_LEVEL:-info}" \
  "${INIT_FLAGS[@]}"
