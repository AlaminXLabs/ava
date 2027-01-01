"""Official WhatsApp (Meta Cloud API): webhook server + Cloudflare quick tunnel."""
import hashlib
import hmac
import json
import queue
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config, whatsapp_bot
from .providers import telegram as tg

FILE = config.HOME / "whatsapp" / "cloud.json"
GRAPH = "https://graph.facebook.com/v23.0/"
PORT = 8790


def load():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}


def ready():
    return all(load().get(k) for k in ("token", "id", "secret", "owner"))


def tell(text):
    print(text, flush=True)
    t = config.load().get("telegram") or {}
    for uid in t.get("allowed_user_ids") or []:
        try:
            tg.send_message(t.get("token"), uid, text)
        except tg.TelegramError:
            pass


def graph(path, token, data=None, form=False):
    headers, body = {"Authorization": "Bearer " + token}, None
    if data is not None:
        body = (urllib.parse.urlencode(data) if form else json.dumps(data)).encode()
        headers["Content-Type"] = ("application/x-www-form-urlencoded" if form
                                   else "application/json")
    req = urllib.request.Request(GRAPH + path, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


class Cloud(object):
    def __init__(self, data):
        self.data, self.q, self.seen = data, queue.Queue(), set()

    def get(self, timeout):
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def send(self, to, text):
        text = text or "(empty)"
        for i in range(0, len(text), 3500):
            try:
                graph(load()["id"] + "/messages", load()["token"], {
                    "messaging_product": "whatsapp", "to": to, "type": "text",
                    "text": {"body": text[i:i + 3500]}})
            except urllib.error.HTTPError as e:
                tell("❌ WhatsApp-এ পাঠানো যায়নি (HTTP %s)। টোকেনের মেয়াদ দেখুন।" % e.code)
                return
            except OSError as e:
                print("send failed:", type(e).__name__, flush=True)
                return

    def take(self, payload):
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                for m in change.get("value", {}).get("messages", []):
                    if (m.get("type") != "text" or m.get("from") != self.data["owner"]
                            or m.get("id") in self.seen
                            or time.time() - int(m.get("timestamp", 0)) > 600):
                        continue
                    self.seen.add(m.get("id"))
                    self.q.put({"type": "message", "from": m["from"],
                                "text": m["text"]["body"]})


def make_server(cloud, verify, port=PORT):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body=b""):
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("hub.verify_token", [""])[0] == verify:
                self.reply(200, q.get("hub.challenge", [""])[0].encode())
            else:
                self.reply(403)

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 < size <= 1000000:
                return self.reply(400)
            raw = self.rfile.read(size)
            good = "sha256=" + hmac.new(cloud.data["secret"].encode(), raw,
                                        hashlib.sha256).hexdigest()
            if not hmac.compare_digest(good, self.headers.get("X-Hub-Signature-256", "")):
                return self.reply(403)
            self.reply(200)
            try:
                cloud.take(json.loads(raw.decode()))
            except (ValueError, KeyError, AttributeError):
                pass
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def tunnel():
    proc = subprocess.Popen(
        ["cloudflared", "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:%d" % PORT],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    found = queue.Queue()

    def pump():
        for line in proc.stdout:
            m = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", line)
            if m:
                found.put(m.group(0))
    threading.Thread(target=pump, daemon=True).start()
    try:
        return proc, found.get(timeout=60)
    except queue.Empty:
        proc.terminate()
        return None, None


def register(data, url, verify):
    app_id = data.get("app_id") or graph("app", data["token"])["id"]
    if app_id != data.get("app_id"):
        FILE.write_text(json.dumps(dict(load(), app_id=app_id)))
    graph(app_id + "/subscriptions", "%s|%s" % (app_id, data["secret"]), {
        "object": "whatsapp_business_account", "callback_url": url,
        "verify_token": verify, "fields": "messages"}, form=True)
    if data.get("account"):
        graph(data["account"] + "/subscribed_apps", data["token"], {})


def main():
    if not ready():
        print("WhatsApp Cloud is not fully set up.")
        return 1
    data, verify = load(), secrets.token_hex(16)
    cloud = Cloud(data)
    server = make_server(cloud, verify)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    proc, url = tunnel()
    if not url:
        tell("❌ WhatsApp টানেল চালু হয়নি।")
        return 1
    problem = ""
    for _ in range(6):
        time.sleep(10)
        try:
            register(data, url, verify)
            tell("✅ অফিসিয়াল WhatsApp চালু। টেস্ট নম্বরে মেসেজ দিন।")
            break
        except urllib.error.HTTPError as e:
            problem = "HTTP %s: %s" % (e.code, e.read().decode(errors="replace")[:300])
        except (OSError, ValueError, KeyError) as e:
            problem = type(e).__name__
    else:
        tell("❌ Meta-তে webhook বসানো যায়নি। " + problem)
        proc.terminate()
        time.sleep(600)
        return 1
    agents = {}
    try:
        while proc.poll() is None:
            ev = cloud.get(30)
            if ev:
                try:
                    whatsapp_bot._on_message(cloud, ev, agents)
                except Exception as e:
                    cloud.send(ev["from"], "Error: %s" % type(e).__name__)
    except KeyboardInterrupt:
        pass
    finally:
        proc.terminate()
    return 1


# CLOUD_PLUS
from . import wacloudplus as _plus
_plus.attach(sys.modules[__name__])

if __name__ == "__main__":
    sys.exit(main())
