"""Universal bridge: any platform (Slack, LINE, Matrix, n8n, a small script...)
can talk to AVA through plain HTTP, so new platforms need no AVA changes.

  POST /message   header  Authorization: Bearer <token>
                  body    {"uid": "...", "chat": "...", "text": "..."}   -> 202
  GET  /poll?chat=<chat>&wait=<seconds, max 25>   (same header)
                  -> {"messages": ["AVA's replies and approval questions", ...]}
  GET  /health    -> {"ok": true}

Config (channels.webhook): token (16+ characters, required), port (8787),
host (127.0.0.1; change only if you know what you are doing), owner_ids.
The "uid" you send is the id that must be listed in owner_ids.
"""
import hmac
import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from ..core.channel import Channel, Incoming

NAME = "webhook"
DESCRIPTION = "HTTP bridge so any messaging platform can talk to AVA"
MAX_BODY = 20000


class WebhookChannel(Channel):
    name = "webhook"

    def __init__(self, token, host="127.0.0.1", port=8787):
        Channel.__init__(self)
        self.token = token
        self.inbox = queue.Queue()
        self.outbox = {}
        self.cond = threading.Condition()
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, code, obj):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _authed(self):
                got = self.headers.get("Authorization", "")
                return hmac.compare_digest(got, "Bearer " + outer.token)

            def do_POST(self):
                if urlparse(self.path).path != "/message":
                    return self._json(404, {"error": "not found"})
                if not self._authed():
                    return self._json(401, {"error": "bad token"})
                try:
                    n = int(self.headers.get("Content-Length", "0"))
                    if n <= 0 or n > MAX_BODY:
                        return self._json(413, {"error": "bad size"})
                    d = json.loads(self.rfile.read(n).decode("utf-8"))
                    uid, text = str(d["uid"]), str(d["text"])
                    chat = str(d.get("chat") or uid)
                except (ValueError, KeyError, TypeError):
                    return self._json(400, {"error": "need uid and text"})
                outer.inbox.put(Incoming(uid, chat, text, str(d.get("name", ""))))
                self._json(202, {"ok": True})

            def do_GET(self):
                u = urlparse(self.path)
                if u.path == "/health":
                    return self._json(200, {"ok": True})
                if u.path != "/poll":
                    return self._json(404, {"error": "not found"})
                if not self._authed():
                    return self._json(401, {"error": "bad token"})
                q = parse_qs(u.query)
                chat = (q.get("chat") or [""])[0]
                try:
                    wait = max(0.0, min(25.0, float((q.get("wait") or ["0"])[0])))
                except ValueError:
                    wait = 0.0
                self._json(200, {"messages": outer._take(chat, wait)})

        self.server = HTTPServer((host, int(port)), H)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def _take(self, chat, wait):
        end = time.time() + wait
        with self.cond:
            while not self.outbox.get(chat) and time.time() < end:
                self.cond.wait(max(0.05, end - time.time()))
            return self.outbox.pop(chat, [])

    def poll(self, timeout):
        try:
            out = [self.inbox.get(timeout=timeout)]
        except queue.Empty:
            return []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                return out

    def send(self, chat, text):
        with self.cond:
            self.outbox.setdefault(chat, []).append(text)
            self.cond.notify_all()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def create(cfg):
    token = str(cfg.get("token", ""))
    if len(token) < 16:
        raise ValueError("set channels.webhook.token to a secret of 16+ characters")
    return WebhookChannel(token, cfg.get("host", "127.0.0.1"), cfg.get("port", 8787))
