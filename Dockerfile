# ---------------------------------------------------------------------------
# Odoo 17 (CareerBook build) — image for Render.com
# ---------------------------------------------------------------------------
FROM python:3.11-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8

# --- OS deps -----------------------------------------------------------------
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential python3-dev libpq-dev libxml2-dev libxslt1-dev \
        libldap2-dev libsasl2-dev libjpeg-dev libffi-dev zlib1g-dev \
        libssl-dev libopenjp2-7-dev liblcms2-dev \
        npm curl ca-certificates git postgresql-client \
        fonts-dejavu-core fonts-noto-core fonts-noto-cjk \
        xfonts-75dpi xfonts-base \
    && curl -sSL -o /tmp/wkhtmltox.deb \
        https://github.com/wkhtmltopdf/packaging/releases/download/0.12.6.1-3/wkhtmltox_0.12.6.1-3.bookworm_amd64.deb \
    && apt-get install -y --no-install-recommends /tmp/wkhtmltox.deb \
    && rm -f /tmp/wkhtmltox.deb \
    && npm install -g rtlcss \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/odoo

# --- Python deps (cached layer) ---------------------------------------------
COPY requirements.txt /opt/odoo/requirements.txt
RUN pip install --upgrade pip wheel setuptools \
    && pip install -r /opt/odoo/requirements.txt \
    && pip install psycopg2-binary

# --- Source ------------------------------------------------------------------
COPY . /opt/odoo

RUN mkdir -p /var/lib/odoo/filestore /var/lib/odoo/sessions \
    && chmod +x /opt/odoo/odoo-bin /opt/odoo/deploy/render-entrypoint.sh

ENV ODOO_DATA_DIR=/var/lib/odoo
EXPOSE 8069

CMD ["/opt/odoo/deploy/render-entrypoint.sh"]
