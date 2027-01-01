"""WhatsApp setup screen (this phone only) and changing to a new number.

python -m ava.wapanel        show the address of the screen
python -m ava.wapanel new    remove the old numbers and give new ones
"""
import html
import http.server
import json
import os
import secrets
import shutil
import sys
import time
import urllib.parse

from . import config
from .cronlib import HOME

DIR = HOME / "whatsapp"
STATUS = DIR / "status.json"
RESTART = DIR / "restart"
PORT = 8767
BN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
OLD = ("lids.json", "contacts.json", "told", "last_hello", "status.json")


def phone(value):
    digits = "".join(c for c in str(value).translate(BN) if c.isdigit())
    if len(digits) == 11 and digits.startswith("01"):
        digits = "88" + digits
    return digits if 10 <= len(digits) <= 15 else ""


def state():
    try:
        return json.loads(STATUS.read_text())
    except (OSError, ValueError):
        return {}


def note(**values):
    DIR.mkdir(parents=True, exist_ok=True)
    values["at"] = time.strftime("%H:%M:%S")
    STATUS.write_text(json.dumps(values))


def forget():
    """Remove the current WhatsApp login and everything tied to the old numbers."""
    shutil.rmtree(str(DIR / "session"), ignore_errors=True)
    shutil.rmtree(str(DIR / "media"), ignore_errors=True)
    for name in OLD:
        if (DIR / name).exists():
            (DIR / name).unlink()
    shutil.rmtree(str(DIR / "outbox"), ignore_errors=True)
    shutil.rmtree(str(DIR / "contacts_out"), ignore_errors=True)
    cfg = config.load()
    cfg.pop("whatsapp", None)
    config.save(cfg)
    DIR.mkdir(parents=True, exist_ok=True)
    RESTART.write_text("1")


def new_numbers(ava, mine):
    ava, mine = phone(ava), phone(mine)
    if not ava:
        return "AVA's number is not a full phone number. Nothing changed."
    forget()
    cfg = config.load()
    cfg["whatsapp"] = {"owner": ava, "allowed": [ava] + ([mine] if mine and mine != ava else [])}
    config.save(cfg)
    return "New numbers saved. A pairing code appears shortly (WhatsApp must be running)."


def attach(bot):
    plain_get = bot.Bridge.get

    def get(self, timeout):
        end = time.time() + timeout
        while True:  # short steps, so a change on the setup screen is noticed quickly
            if RESTART.exists():
                RESTART.unlink()
                if getattr(self, "started_after", False):
                    return {"type": "exit"}
            self.started_after = True
            event = plain_get(self, min(2, max(0.1, end - time.time())))
            if event or time.time() >= end:
                break
        kind = event.get("type") if event else None
        if kind == "pair":
            note(state="pairing", code=event.get("code"))
        elif kind == "status":
            note(state=event.get("msg"))
        elif kind == "error":
            note(state="error", message=str(event.get("msg"))[:300])
        elif kind == "exit":
            note(**dict(state(), state="stopped"))
        return event

    bot.Bridge.get = get


def key():
    DIR.mkdir(parents=True, exist_ok=True)
    path = DIR / "panel.key"
    if not path.exists():
        path.write_text(secrets.token_urlsafe(16))
        os.chmod(str(path), 0o600)
    return path.read_text().strip()


def address():
    return "http://127.0.0.1:%d/?key=%s" % (PORT, key())


def cloud_info():
    from . import wacloudplus
    try:
        return wacloudplus.health() + "\n" + wacloudplus.usage()
    except Exception as error:
        return "not available: %s" % type(error).__name__


def page(message=""):
    cfg = config.load().get("whatsapp") or {}
    now = state()
    token = html.escape(key())

    def form(action, button, fields=""):
        return ("<form method=post action='/?key=%s'><input type=hidden name=do value=%s>%s"
                "<button>%s</button></form>" % (token, action, fields, button))

    def field(name, label, kind="text"):
        return "<label>%s<input type=%s name=%s autocomplete=off></label>" % (label, kind, name)

    mine = [n for n in cfg.get("allowed", []) if n != cfg.get("owner")]
    official = os.path.exists(str(DIR / "cloud.json"))
    return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<title>AVA WhatsApp</title><style>body{font-family:sans-serif;margin:16px;max-width:520px}"
            "section{border:1px solid #ccc;border-radius:10px;padding:12px;margin:12px 0}"
            "input,button{display:block;width:100%%;padding:10px;margin:6px 0;box-sizing:border-box}"
            ".code{font-size:28px;letter-spacing:4px}pre{white-space:pre-wrap}</style>"
            "<h1>AVA WhatsApp</h1><p><a href='#unofficial'>Unofficial</a> | <a href='#official'>Official</a> | "
            "<a href='/?key=%s'>Refresh</a></p><p><b>%s</b></p>"
            "<section id=unofficial><h2>Unofficial (pairing code, number can be banned)</h2>"
            "<p>AVA number: %s<br>Your number: %s<br>Status: %s %s</p><p class=code>%s</p><p>%s</p>"
            "%s%s%s%s</section>"
            "<section id=official><h2>Official (Meta Cloud API)</h2><pre>%s</pre>%s</section>") % (
        token, html.escape(message),
        "+" + cfg["owner"] if cfg.get("owner") else "not set", "+" + mine[0] if mine else "same as AVA",
        html.escape(str(now.get("state", "not started"))), html.escape(str(now.get("at", ""))),
        html.escape(str(now.get("code", "")) if now.get("state") == "pairing" else ""),
        html.escape(str(now.get("message", ""))),
        form("numbers", "Remove old numbers and save new ones",
             field("ava", "AVA's new number") + field("mine", "Your number")),
        form("test", "Send test message"), form("restart", "Reconnect"),
        form("forget", "Disconnect and remove numbers"),
        html.escape(cloud_info() if official else "Not set up."),
        form("cloud", "Save official settings",
             field("token", "Access token", "password") + field("id", "Phone number ID")
             + field("secret", "App secret", "password") + field("owner", "Your number")
             + field("account", "Business account ID")))


def act(data):
    do = data.get("do", "")
    if do == "numbers":
        return new_numbers(data.get("ava", ""), data.get("mine", ""))
    if do == "forget":
        forget()
        return "Disconnected. Also remove the device in WhatsApp > Linked devices."
    if do == "restart":
        DIR.mkdir(parents=True, exist_ok=True)
        RESTART.write_text("1")
        return "Reconnecting."
    if do == "test":
        from .tools import wa_send
        return wa_send.run({"text": "AVA test message"})
    if do == "cloud":
        new = {k: data.get(k, "").strip() for k in ("token", "id", "secret", "owner", "account")}
        new["owner"] = phone(new["owner"])
        if not all(new[k] for k in ("token", "id", "secret", "owner")):
            return "Fill token, phone number ID, app secret and your number."
        DIR.mkdir(parents=True, exist_ok=True)
        (DIR / "cloud.json").write_text(json.dumps(new))
        os.chmod(str(DIR / "cloud.json"), 0o600)
        return "Saved. Restart ava-run."
    return "Unknown action."


def make_server(port=PORT):
    class Handler(http.server.BaseHTTPRequestHandler):
        def allowed(self):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            host = self.headers.get("Host", "").split(":")[0]
            return host in ("127.0.0.1", "localhost") and secrets.compare_digest(
                query.get("key", [""])[0].encode(), key().encode())

        def send(self, text):
            data = text.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.send(page()) if self.allowed() else self.send_error(403)

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if not self.allowed() or not 0 < size <= 10000:
                return self.send_error(403)
            data = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(size).decode()).items()}
            self.send(page(act(data)))

        def log_message(self, *args):
            pass

    return http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    if sys.argv[1:] == ["new"]:
        print("This removes the old WhatsApp numbers and login.")
        ava = input("AVA's new WhatsApp number (880...): ")
        mine = input("Your number (Enter = same as AVA): ")
        return print(new_numbers(ava, mine))
    print("Open in the phone browser:\n" + address())
    try:
        make_server().serve_forever()
    except OSError:
        print("The screen is already running; use the address above.")
        if sys.argv[1:] == ["serve"]:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
