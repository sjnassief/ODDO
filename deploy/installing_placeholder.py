#!/usr/bin/env python3
# ---------------------------------------------------------------------------
# "Starting…" placeholder server
#
# Railway (and friends) healthcheck $PORT from the moment the container boots,
# and route the public domain to it. Odoo itself only binds the port AFTER the
# module install finishes — on a first boot that is several minutes during
# which the platform sees a dead app: 502 Bad Gateway, "crashed" status and
# restarts that can interrupt the install half-way.
#
# This tiny server holds 0.0.0.0:$PORT for exactly that window and answers
# every path with a friendly status page (HTTP 200, so healthchecks pass).
# The entrypoint kills it right before handing the port over to Odoo.
#
# Usage: python3 installing_placeholder.py <port>
# ---------------------------------------------------------------------------
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", "8069"))

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="10">
<title>Odoo is starting…</title>
<style>
  body{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:#FAFAFA;
       color:#002244;display:flex;align-items:center;justify-content:center;
       min-height:100vh;margin:0}
  .card{max-width:30rem;padding:2.5rem;text-align:center}
  .dot{width:14px;height:14px;border-radius:50%;background:#00BFA5;display:inline-block;
       animation:pulse 1.2s ease-in-out infinite}
  @keyframes pulse{0%,100%{opacity:.25;transform:scale(.8)}50%{opacity:1;transform:scale(1)}}
  h1{font-size:1.4rem;margin:1.2rem 0 .4rem}
  p{color:#757575;line-height:1.7;margin:.2rem 0}
  hr{border:none;border-top:1px solid #e0e0e0;margin:1.4rem 0}
</style>
</head>
<body>
  <div class="card">
    <span class="dot"></span>
    <h1>Odoo is being set up…</h1>
    <p>The first boot installs the database — this usually takes 5&ndash;15 minutes.</p>
    <p>This page refreshes automatically, no need to do anything.</p>
    <hr>
    <p dir="rtl" lang="ar">أودو جاري التجهيز… أول تشغيل بيثبّت قاعدة البيانات وبياخد عادةً من ٥ لـ ١٥ دقيقة.</p>
    <p dir="rtl" lang="ar">الصفحة هتتحدّث لوحدها — مش محتاج تعمل أي حاجة.</p>
  </div>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _respond(self, include_body):
        body = PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if include_body:
            self.wfile.write(body)

    def do_GET(self):
        self._respond(include_body=True)

    def do_HEAD(self):
        self._respond(include_body=False)

    def log_message(self, *_args):
        pass  # keep the deploy log readable


if __name__ == "__main__":
    with ThreadingHTTPServer(("0.0.0.0", PORT), Handler) as httpd:
        print(f">> placeholder: serving 'starting' page on 0.0.0.0:{PORT}", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
