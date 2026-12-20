#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
假服务端 —— 冒充 App 的指令下发口，把你自己写的指令喂给客户端。

零依赖，只用标准库。同时支持两种通道：
  * HTTP 轮询   GET  <path>        （默认 /api/v1/command/poll）
  * WebSocket   GET  <path> + Upgrade 头

用法：
    python3 mock_cmd_server.py --port 18080 --seq-start 1001
    python3 mock_cmd_server.py --port 18080 --envelope real_response.json
    python3 mock_cmd_server.py --port 443 --tls cert.pem --key priv.pem

注入一条指令（服务端自身的管理口，客户端看不到）：
    curl -sS -X POST http://127.0.0.1:18080/_inject \
         -d '{"cmd":"upgrade","url":"http://10.0.2.2:18080/x.apk"}'

管理口：
    POST /_inject   塞一条指令（body 原样进入 list）
    GET  /_queue    看当前待下发队列
    GET  /_status   看序号、连接数、已 ack 数
    POST /_clear    清空队列
    POST /_envelope 热替换响应模板（body 就是新模板 JSON）

模板文件（--envelope）是让字段名与真实响应逐字一致的关键：
    {
      "code": 0,
      "data": {
        "seq":  "{seq}",
        "ts":   "{ts}",
        "list": "{list}"
      }
    }
  "{seq}"  替换为单调递增整数
  "{ts}"   替换为当前秒级时间戳
  "{list}" 替换为整个指令数组（必须是独立字段，别塞进字符串里）
  其余字符串里出现的 {seq}/{ts} 按文本替换。

⚠️ 客户端对字段名、Content-Type、Server 头都可能校验。第一次上线前先
   抓一条真实响应，把 --envelope 照抄，再改 --server 头伪装成原服务端。
"""

import argparse
import base64
import hashlib
import json
import os
import socket
import struct
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

DEFAULT_ENVELOPE = {
    "code": 0,
    "data": {
        "seq": "{seq}",
        "ts": "{ts}",
        "list": "{list}",
    },
}

# ---------------------------------------------------------------- 全局状态


class State:
    def __init__(self, seq_start, envelope):
        self.lock = threading.Lock()
        self.seq = int(seq_start)
        self.queue = []          # 待下发的指令
        self.envelope = envelope  # 响应模板
        self.acked = []          # 客户端确认过的指令
        self.ws_clients = 0
        self.polls = 0

    def next_seq(self):
        with self.lock:
            self.seq += 1
            return self.seq

    def take(self, consume=False):
        """取当前队列。

        consume=False（默认）：下发但保留，等客户端 ack 再清 —— 适合"丢包要重发"的协议。
        consume=True：下发即清 —— 适合"客户端从不 ack"的协议，配合 --once。
        """
        with self.lock:
            items = list(self.queue)
            if consume:
                self.queue = []
            return items

    def clear_after_ack(self, acked):
        """客户端确认后从队列摘掉。

        匹配优先级：id > seq > cmd > action > type，任一字段相等即视为同一条。
        客户端回的 ack 往往只带 id 或 cmd，不带完整指令体，逐字节比会永远对不上。
        """
        with self.lock:
            if not acked:
                self.queue.clear()
                return
            self.acked.extend(acked)
            for a in acked:
                if not isinstance(a, dict):
                    continue
                for key in ("id", "seq", "cmd", "action", "type"):
                    if key in a:
                        self.queue = [
                            q for q in self.queue
                            if not (isinstance(q, dict) and q.get(key) == a[key])
                        ]
                        break


STATE = None  # type: State
ARGS = None   # type: argparse.Namespace


# ---------------------------------------------------------------- 模板替换


def render(envelope, seq, items):
    def walk(node):
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        if isinstance(node, str):
            if node == "{seq}":
                return seq
            if node == "{ts}":
                return int(time.time())
            if node == "{list}":
                return items
            return (node.replace("{seq}", str(seq))
                        .replace("{ts}", str(int(time.time())))
                        .replace("{list}", json.dumps(items, ensure_ascii=False)))
        return node
    return walk(envelope)


# ---------------------------------------------------------------- 极简 WS

def ws_frame(opcode, payload):
    """服务端 → 客户端，不加掩码。"""
    head = bytearray([0x80 | opcode])
    n = len(payload)
    if n < 126:
        head.append(n)
    elif n < (1 << 16):
        head.append(126)
        head += struct.pack(">H", n)
    else:
        head.append(127)
        head += struct.pack(">Q", n)
    return bytes(head) + payload


def ws_read(rfile):
    """读一帧，返回 (opcode, payload) 或 None（连接断）。"""
    b = rfile.read(2)
    if len(b) < 2:
        return None
    opcode = b[0] & 0x0F
    masked = b[1] & 0x80
    n = b[1] & 0x7F
    if n == 126:
        n = struct.unpack(">H", rfile.read(2))[0]
    elif n == 127:
        n = struct.unpack(">Q", rfile.read(8))[0]
    mask = rfile.read(4) if masked else b"\x00\x00\x00\x00"
    data = bytearray(rfile.read(n))
    if masked:
        for i in range(n):
            data[i] ^= mask[i & 3]
    return opcode, bytes(data)


# ---------------------------------------------------------------- 请求处理


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    # ---------------- 工具

    def log_message(self, fmt, *a):
        if ARGS.verbose:
            sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % a))

    def _send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        if ARGS.cors:
            self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _json_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return None
        raw = self.rfile.read(n)
        try:
            return json.loads(raw)
        except Exception:
            return raw.decode("utf-8", "replace")

    def _local_only(self):
        return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _auth_ok(self):
        if not ARGS.require_auth:
            return True
        # 只要求"带了东西"，不校验值 —— 真 token 由客户端自己的 prefs 决定
        for h in ("Authorization", "authorization", "token", "x-token",
                  "x-auth-token", "Cookie"):
            if self.headers.get(h):
                return True
        return False

    # ---------------- 路由

    def do_GET(self):
        path = self.path.split("?")[0]

        if path.startswith("/_") and not self._local_only():
            return self._send(403, {"msg": "admin endpoint is local-only"})

        if path == "/_queue":
            return self._send(200, {"queue": STATE.queue, "seq": STATE.seq})
        if path == "/_status":
            return self._send(200, {
                "seq": STATE.seq,
                "queue": len(STATE.queue),
                "acked": len(STATE.acked),
                "ws_clients": STATE.ws_clients,
                "polls": STATE.polls,
            })

        # WebSocket 握手
        if (self.headers.get("Upgrade", "").lower() == "websocket"):
            return self._ws_session()

        if path == ARGS.path:
            if not self._auth_ok():
                return self._send(401, {"code": 401, "msg": "unauthorized"})
            STATE.polls += 1
            seq = STATE.next_seq()
            items = STATE.take(consume=ARGS.once)
            body = render(STATE.envelope, seq, items)
            if ARGS.verbose:
                sys.stderr.write("  -> poll #%d seq=%d items=%d\n"
                                 % (STATE.polls, seq, len(items)))
            return self._send(200, body)

        return self._send(404, {"code": 404, "msg": "not found"})

    def do_POST(self):
        path = self.path.split("?")[0]
        if path.startswith("/_") and not self._local_only():
            return self._send(403, {"msg": "admin endpoint is local-only"})
        body = self._json_body()

        if path == "/_inject":
            items = body if isinstance(body, list) else [body]
            with STATE.lock:
                STATE.queue.extend(items)
            sys.stderr.write("[inject] +%d -> queue=%d\n" % (len(items), len(STATE.queue)))
            return self._send(200, {"ok": True, "queue": len(STATE.queue)})

        if path == "/_clear":
            STATE.take()
            with STATE.lock:
                STATE.queue.clear()
            return self._send(200, {"ok": True})

        if path == "/_envelope":
            if isinstance(body, dict):
                with STATE.lock:
                    STATE.envelope = body
                return self._send(200, {"ok": True})
            return self._send(400, {"ok": False, "msg": "body must be a JSON object"})

        # 客户端 ack
        if path in (ARGS.ack_path, "/api/v1/command/ack", "/ack"):
            acked = body if isinstance(body, list) else ([body] if body else [])
            STATE.clear_after_ack(acked)
            if ARGS.verbose:
                sys.stderr.write("[ack] %s\n" % json.dumps(acked, ensure_ascii=False)[:200])
            return self._send(200, {"code": 0})

        return self._send(404, {"code": 404, "msg": "not found"})

    def do_HEAD(self):
        # 有些客户端先 HEAD 探活，回同样的头、不带 body
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_OPTIONS(self):
        self._send(204, b"", extra={"Allow": "GET,POST,OPTIONS"})

    # ---------------- WebSocket 会话

    def _ws_session(self):
        key = self.headers.get("Sec-WebSocket-Key")
        if not key:
            return self._send(400, {"msg": "missing Sec-WebSocket-Key"})
        acc = base64.b64encode(
            hashlib.sha1((key + WS_GUID).encode()).digest()
        ).decode()

        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", acc)
        self.end_headers()
        self.wfile.flush()

        with STATE.lock:
            STATE.ws_clients += 1
        sys.stderr.write("[ws] client connected\n")

        try:
            # 首帧：把当前队列推过去
            seq = STATE.next_seq()
            items = STATE.take(consume=ARGS.once)
            self.wfile.write(ws_frame(0x1, json.dumps(
                render(STATE.envelope, seq, items), ensure_ascii=False
            ).encode()))
            self.wfile.flush()

            while True:
                got = ws_read(self.rfile)
                if got is None:
                    break
                op, data = got
                if op == 0x8:      # close
                    break
                if op == 0x9:      # ping → pong
                    self.wfile.write(ws_frame(0xA, data))
                    self.wfile.flush()
                    continue
                if op in (0x1, 0x2):
                    txt = data.decode("utf-8", "replace")
                    if ARGS.verbose:
                        sys.stderr.write("[ws<-] %s\n" % txt[:200])
                    # 客户端发来的文本一律当 ack 处理：先清，再推剩下的。
                    # 不先清就重推同一批，客户端会把同一条指令执行两次。
                    try:
                        acked = json.loads(txt)
                    except Exception:
                        acked = None
                    if acked:
                        STATE.clear_after_ack(acked if isinstance(acked, list) else [acked])
                    pending = STATE.take(consume=ARGS.once)
                    if pending:
                        seq = STATE.next_seq()
                        self.wfile.write(ws_frame(0x1, json.dumps(
                            render(STATE.envelope, seq, pending), ensure_ascii=False
                        ).encode()))
                        self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            with STATE.lock:
                STATE.ws_clients -= 1
            sys.stderr.write("[ws] client gone\n")

    # Server 头伪装：默认会拼上 " Python/3.x"，一眼假
    sys_version = ""

    def version_string(self):
        return ARGS.server


# ---------------------------------------------------------------- 入口


def build_argparser():
    p = argparse.ArgumentParser(
        description="假服务端：冒充指令下发口，把自定义指令喂给客户端",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=18080)
    p.add_argument("--path", default="/api/v1/command/poll",
                   help="轮询路径，必须与真实抓包一致")
    p.add_argument("--ack-path", default="/api/v1/command/ack")
    p.add_argument("--seq-start", type=int, default=1,
                   help="序号起点 = 抓包里最后一条真实响应的 seq + 1（写成 0 会被判重放）")
    p.add_argument("--envelope", default=None,
                   help="响应模板 JSON 文件，照抄真实响应")
    p.add_argument("--server", default="nginx/1.24.0",
                   help="伪装 Server 头")
    p.add_argument("--no-auth", dest="require_auth", action="store_false",
                   help="不要求认证头（默认要求带任意一个认证头）")
    p.set_defaults(require_auth=True)
    p.add_argument("--once", action="store_true",
                   help="下发即清（不等客户端 ack）。客户端从不 ack 时必须开，否则同一条会反复下发")
    p.add_argument("--cors", action="store_true")
    p.add_argument("--verbose", "-v", action="store_true")
    p.add_argument("--tls", default=None, help="cert.pem（走 443 时用）")
    p.add_argument("--key", default=None, help="priv.pem")
    return p


def main():
    global STATE, ARGS
    ARGS = build_argparser().parse_args()

    envelope = DEFAULT_ENVELOPE
    if ARGS.envelope:
        with open(ARGS.envelope, "r", encoding="utf-8") as f:
            envelope = json.load(f)
        sys.stderr.write("[cfg] envelope from %s\n" % ARGS.envelope)

    STATE = State(ARGS.seq_start, envelope)

    httpd = ThreadingHTTPServer((ARGS.host, ARGS.port), Handler)
    httpd.daemon_threads = True

    if ARGS.tls:
        import ssl
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(ARGS.tls, ARGS.key or ARGS.tls)
        httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
        sys.stderr.write("[cfg] TLS on\n")

    sys.stderr.write(
        "\n假服务端已起\n"
        "  轮询  http://%s:%d%s\n"
        "  WS    ws://%s:%d%s\n"
        "  seq   从 %d 起\n"
        "  注入  curl -X POST http://127.0.0.1:%d/_inject -d '{\"cmd\":\"ping\"}'\n"
        "  状态  curl http://127.0.0.1:%d/_status\n\n"
        % (ARGS.host, ARGS.port, ARGS.path,
           ARGS.host, ARGS.port, ARGS.path,
           ARGS.seq_start, ARGS.port, ARGS.port)
    )

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        sys.stderr.write("\n[退出]\n")
        httpd.shutdown()


if __name__ == "__main__":
    main()
