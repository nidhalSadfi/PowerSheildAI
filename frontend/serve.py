#!/usr/bin/env python3
"""
Serve the pre-built PowerShield frontend (dist/) locally without Node.

- static files come from ./dist  (SPA fallback to index.html)
- everything under /api is reverse-proxied to the backend (server-side, so no
  browser CORS is involved), including POST/PUT/DELETE/PATCH.

    python3 serve.py                       # http://localhost:5173 -> backend :8000
    BACKEND=http://localhost:8000 PORT=5173 python3 serve.py
"""
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(HERE, "dist")
BACKEND = os.environ.get("BACKEND", "http://localhost:8000").rstrip("/")
PORT = int(os.environ.get("PORT", "5173"))

CT = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript",
      ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png",
      ".jpg": "image/jpeg", ".ico": "image/x-icon", ".map": "application/json", ".webmanifest": "application/manifest+json",
      ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf"}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _proxy(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length else None
        req = urllib.request.Request(BACKEND + self.path, data=body, method=self.command)
        for h in ("Content-Type", "Accept"):
            if self.headers.get(h):
                req.add_header(h, self.headers[h])
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                data, code, ctype = r.read(), r.status, r.headers.get("Content-Type", "application/json")
        except urllib.error.HTTPError as e:
            data, code, ctype = e.read(), e.code, e.headers.get("Content-Type", "application/json")
        except Exception as e:
            data, code, ctype = str(e).encode(), 502, "text/plain"
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _static(self):
        path = self.path.split("?")[0]
        if path == "/":
            path = "/index.html"
        fp = os.path.normpath(os.path.join(DIST, path.lstrip("/")))
        if not fp.startswith(DIST):
            self.send_response(403); self.end_headers(); return
        if not os.path.isfile(fp):
            fp = os.path.join(DIST, "index.html")            # SPA client-side routing
        with open(fp, "rb") as f:
            data = f.read()
        ext = os.path.splitext(fp)[1]
        self.send_response(200)
        self.send_header("Content-Type", CT.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._proxy() if self.path.startswith("/api") else self._static()

    def do_POST(self):   self._proxy()
    def do_PUT(self):    self._proxy()
    def do_DELETE(self): self._proxy()
    def do_PATCH(self):  self._proxy()


if __name__ == "__main__":
    print("PowerShield frontend  ->  http://localhost:%d   (api -> %s)" % (PORT, BACKEND))
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
