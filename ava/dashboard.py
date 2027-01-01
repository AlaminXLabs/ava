"""Read-only web dashboard on this phone only: http://127.0.0.1:8766"""
import html
import http.server
import re
import secrets
import shutil
import sys
import urllib.parse
from pathlib import Path

from .cronlib import HOME

PORT = 8766
SECRET = re.compile(r"(gh[pousr]_|github_pat_|sk-|gsk_|AIza|AVA-)[\w-]+|\d{8,}:[\w-]{30,}")


def _tail(path, lines=15):
    try:
        with open(str(path), "rb") as f:
            f.seek(max(0, path.stat().st_size - 4000))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return "(nothing yet)"
    return SECRET.sub("[hidden]", "\n".join(text.splitlines()[-lines:])) or "(nothing yet)"


def _tasks():
    try:
        from .core import control
        with control.tasks() as data:
            rows = ["#%d [%s] %s %s" % (t["id"], t["status"], t["started"],
                                        t["text"].replace("\n", " ")[:80]) for t in data[-15:]]
        return SECRET.sub("[hidden]", "\n".join(reversed(rows))) or "(no tasks yet)"
    except Exception as e:
        return "not available: %s" % type(e).__name__


def _status():
    from . import config, localllm
    cfg = config.load()
    names = [p.get("name", "?") for p in cfg.get("providers", []) if isinstance(p, dict)]
    if (cfg.get("openrouter") or {}).get("api_key"):
        names.insert(0, "openrouter")
    local = localllm.state()
    return "\n".join([
        "AI providers: " + (", ".join(names) or "none"),
        "Local model: %s | mode %s | %s" % (local.get("title") or "none", local.get("mode", "auto"),
                                            "running" if localllm.healthy() else "stopped"),
        "Free storage: %.1f GB" % (shutil.disk_usage(str(Path.home())).free / 1e9)])


def _learned():
    try:
        from . import learn
        return SECRET.sub("[hidden]", learn.listing())
    except ImportError:
        return "(learning is not installed)"


def page():
    parts = [("Status", _status()), ("Recent tasks", _tasks()),
             ("Reply time", _tail(HOME / "speed.log")), ("Learned", _learned()),
             ("Actions allowed without asking", _tail(HOME / "grants.log"))]
    logs = HOME / "logs"
    if logs.is_dir():
        parts += [("Log: " + p.stem, _tail(p)) for p in sorted(logs.glob("*.log"))[:6]]
    body = "".join("<h2>%s</h2><pre>%s</pre>" % (html.escape(t), html.escape(v)) for t, v in parts)
    return ("<!doctype html><meta charset=utf-8><meta name=viewport "
            "content='width=device-width,initial-scale=1'><meta http-equiv=refresh content=15>"
            "<title>AVA dashboard</title><style>body{font-family:sans-serif;margin:16px}"
            "pre{background:#f2f2f2;padding:10px;white-space:pre-wrap;word-break:break-word;"
            "border-radius:8px}</style><h1>AVA dashboard</h1>" + body)


def make_server(token, port=PORT):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            host = self.headers.get("Host", "").split(":")[0]
            given = query.get("key", [""])[0]
            if host not in ("127.0.0.1", "localhost") or not secrets.compare_digest(
                    given.encode(), token.encode()):
                self.send_error(403)
                return
            data = page().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    return http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    token = secrets.token_urlsafe(16)
    try:
        server = make_server(token)
    except OSError:
        sys.exit("Port %d is busy. The dashboard may already be running." % PORT)
    print("Open in the phone browser:\nhttp://127.0.0.1:%d/?key=%s\nStop: Ctrl+C" % (PORT, token))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")


if __name__ == "__main__":
    main()
