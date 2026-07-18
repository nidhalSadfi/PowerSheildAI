#!/usr/bin/env python3
"""
PowerShield — Control Dashboard server (local).

Serves control-dashboard.html and reverse-proxies /api to the real backend, so
the dashboard drives the backend's own simulator and shows live backend state.
Because the proxy is server-side there is no browser CORS problem, and the
dashboard stays perfectly in sync with the React frontend (both read/drive the
same backend).

    python3 control_server.py                       # http://localhost:8090 -> backend :8000
    BACKEND=http://localhost:8000 PORT=8090 python3 control_server.py
"""
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.environ.get("BACKEND", "http://localhost:8000").rstrip("/")
PORT = int(os.environ.get("PORT", "8090"))
PAGE = os.path.join(HERE, "control-dashboard.html")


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

    def _page(self):
        try:
            with open(PAGE, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except FileNotFoundError:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b"control-dashboard.html not found")

    def do_GET(self):
        self._proxy() if self.path.startswith("/api") else self._page()

    def do_POST(self):   self._proxy()
    def do_PUT(self):    self._proxy()
    def do_DELETE(self): self._proxy()
    def do_PATCH(self):  self._proxy()


if __name__ == "__main__":
    print("PowerShield Control Dashboard -> http://localhost:%d   (api -> %s)" % (PORT, BACKEND))
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
