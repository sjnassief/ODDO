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
# Installing base+web+theme takes several minutes during which the HTTP port
# would never answer. Doing it in the same process that serves traffic means
# the platform healthcheck kills the container mid-install, and the next boot
# starts over from an empty database -> infinite crash loop.
# So: run the install to completion in a separate, short-lived process
# (no HTTP listener, no cron), and only then start the real server.
if [[ ${#INIT_FLAGS[@]} -gt 0 ]]; then
  echo ">> Pass 1/2: running module install/update to completion (no HTTP yet)..."
  python3 /opt/odoo/odoo-bin \
    "${COMMON_FLAGS[@]}" \
    --no-http \
    --max-cron-threads=0 \
    --stop-after-init \
    "${INIT_FLAGS[@]}"
  echo ">> Pass 1/2 finished OK."
else
  echo ">> Database already initialised -> skipping install pass."
fi

# --- pass 2: serve ----------------------------------------------------------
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
