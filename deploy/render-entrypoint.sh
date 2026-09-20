#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Render entrypoint for Odoo 17 (CareerBook)
#
# Render gives us:
#   $PORT             -> the port the web service must listen on
#   $DATABASE_URL     -> postgres://user:pass@host:port/dbname  (from the DB)
# We translate those into Odoo CLI flags.
# ---------------------------------------------------------------------------
set -euo pipefail

PORT="${PORT:-8069}"
DATA_DIR="${ODOO_DATA_DIR:-/var/lib/odoo}"
ADDONS="${ODOO_ADDONS_PATH:-/opt/odoo/addons,/opt/odoo/odoo/addons,/opt/odoo/custom_addons}"

# ---- parse DATABASE_URL ----------------------------------------------------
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

  # url-decode the password (Render may percent-encode it)
  DB_PASSWORD="$(python3 -c 'import sys,urllib.parse;print(urllib.parse.unquote(sys.argv[1]))' "$DB_PASSWORD")"
else
  DB_HOST="${DB_HOST:-localhost}"
  DB_PORT="${DB_PORT:-5432}"
  DB_USER="${DB_USER:-odoo}"
  DB_PASSWORD="${DB_PASSWORD:-odoo}"
  DB_NAME="${DB_NAME:-odoo}"
fi

mkdir -p "$DATA_DIR/filestore" "$DATA_DIR/sessions"

echo ">> Odoo starting on port ${PORT} | db=${DB_NAME}@${DB_HOST}:${DB_PORT}"

# ---- wait for postgres -----------------------------------------------------
for i in $(seq 1 30); do
  if PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" \
       -d "$DB_NAME" -c 'select 1' >/dev/null 2>&1; then
    echo ">> Postgres is ready."
    break
  fi
  echo ">> Waiting for Postgres ($i/30)..."
  sleep 2
done

# ---- first boot: install base modules automatically ------------------------
INIT_FLAGS=()
TABLE_COUNT="$(PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" \
  -d "$DB_NAME" -tAc "select count(*) from information_schema.tables where table_name='ir_module_module'" 2>/dev/null || echo 0)"

if [[ "$TABLE_COUNT" == "0" ]]; then
  echo ">> Empty database detected -> initialising with: ${ODOO_INIT_MODULES:-base,web,careerbook_theme}"
  INIT_FLAGS+=(-i "${ODOO_INIT_MODULES:-base,web,careerbook_theme}" --without-demo="${ODOO_WITHOUT_DEMO:-all}")
elif [[ -n "${ODOO_UPDATE_MODULES:-}" ]]; then
  echo ">> Updating modules: ${ODOO_UPDATE_MODULES}"
  INIT_FLAGS+=(-u "${ODOO_UPDATE_MODULES}")
fi

# ---- master (database manager) password ------------------------------------
# Odoo only accepts this through a config file, not a CLI flag.
CONF_FILE=/tmp/odoo.conf
cat > "$CONF_FILE" <<EOF
[options]
admin_passwd = ${ODOO_ADMIN_PASSWD:-please-change-me}
list_db = False
EOF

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
  --limit-time-cpu="${ODOO_LIMIT_TIME_CPU:-600}" \
  --limit-time-real="${ODOO_LIMIT_TIME_REAL:-1200}" \
  --log-level="${ODOO_LOG_LEVEL:-info}" \
  "${INIT_FLAGS[@]}"
