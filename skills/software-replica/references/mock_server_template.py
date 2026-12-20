#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local stand-in (mock) server template for protocol reproduction (step 6).

Run:
    python mock_server_template.py --host 127.0.0.1 --port 8080

Points a client at 127.0.0.1 (hosts file or proxy rule), e.g.:
    127.0.0.1  api.example.com

Then implement handler() to match the captured contract (request fields, signature
algorithm, response schema). Edit the CONTRACT block below.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ---- CONTRACT (replace with the real captured values) ----
SALT = b"CHANGE_ME"
VALID_KEYS = {b"ABCD-1234-5678"}  # demo only


def sign(key: str, hwid: str, ts: str) -> str:
    # demo: md5(key + hwid + ts + SALT) — verify against captured traffic first
    return hashlib.md5(key.encode() + hwid.encode() + ts.encode() + SALT).hexdigest()


def handler_body(path: str, body: dict) -> tuple[int, dict]:
    if path == "/api/verify":
        key = str(body.get("key", ""))
        hwid = str(body.get("hwid", ""))
        ts = str(body.get("ts", ""))
        sig = str(body.get("sign", ""))
        if sign(key, hwid, ts) != sig:
            return 200, {"ok": False, "err": "bad_sign"}
        ok = key.encode() in VALID_KEYS
        return 200, {"ok": ok, "expire": 1735689600, "err": "" if ok else "bad_key"}
    return 404, {"ok": False, "err": "not_found"}


class Handler(BaseHTTPRequestHandler):
    def _read_json(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw or b"{}")
        except Exception:
            return {}

    def do_POST(self):
        code, obj = handler_body(self.path, self._read_json())
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        code, obj = handler_body(self.path, {})
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        print(f"[{time.strftime('%H:%M:%S')}] " + fmt % args)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--reply", help="JSON string returned for ANY request (quick test)")
    args = ap.parse_args()
    if args.reply:
        payload = args.reply.encode()

        class Fixed(Handler):
            def _send(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = do_POST = do_PUT = _send
        srv = ThreadingHTTPServer((args.host, args.port), Fixed)
    else:
        srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"mock server on http://{args.host}:{args.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
