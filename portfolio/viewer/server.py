#!/usr/bin/env python3
"""Static portfolio viewer with reliable inline and attachment PDF routes."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
PDF = ROOT / "CareerBook-System-Portfolio-AR.pdf"
ZIP = ROOT / "CareerBook-Portfolio.zip"

class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        super().end_headers()

    def do_GET(self):
        route = urlparse(self.path).path
        if route == "/download-zip":
            data = ZIP.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="CareerBook-Portfolio.zip"')
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if route in ("/download", "/pdf"):
            data = PDF.read_bytes()
            self.send_response(200)
            # Use a binary MIME type for the download route so browsers cannot
            # silently open the PDF viewer instead of saving the file.
            content_type = "application/octet-stream" if route == "/download" else "application/pdf"
            disposition = "attachment" if route == "/download" else "inline"
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Disposition", f'{disposition}; filename="CareerBook-System-Portfolio-AR.pdf"')
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
