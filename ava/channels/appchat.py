"""AVA Chat: server for the Android app (users, bots, groups)."""
import atexit
import contextlib
import fcntl
import hmac
import json
import os
import queue
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .. import config
from ..core.channel import Channel, Incoming

NAME = "appchat"
DESCRIPTION = "Android chat app (users, bots, groups)"
HELP = ("add user NAME | add bot NAME ROLE | group NAME [members] | "
        "join GROUP NAME | remove NAME | list")


@contextlib.contextmanager
def db(save=False):
    config.HOME.mkdir(parents=True, exist_ok=True)
    path = config.HOME / "appchat.json"
    with open(str(config.HOME / "appchat.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            d = json.loads(path.read_text())
        except FileNotFoundError:
            d = {"users": {}, "groups": {}, "msgs": {}, "next": 1}
        yield d
        if save:
            tmp = config.HOME / "appchat.tmp"
            tmp.write_text(json.dumps(d, ensure_ascii=False))
            os.chmod(str(tmp), 0o600)
            tmp.replace(path)


def admin(line, show_keys=True):
    """Add or remove users, bots and groups. Returns a text result."""
    a = str(line).strip().lstrip("/").split()
    if not a:
        return HELP
    cmd = a[0].lower()
    with db(save=True) as d:
        users, groups = d["users"], d["groups"]

        def bad(n):
            return (not re.fullmatch(r"[a-z0-9_]{2,20}", n) or n in ("ava", "owner")
                    or n in users or n in groups)

        if cmd == "add" and len(a) >= 3 and a[1] in ("user", "bot"):
            n = a[2].lower()
            if bad(n):
                return "Name must be new, 2-20 characters: a-z 0-9 _"
            if a[1] == "user":
                users[n] = {"type": "user", "key": secrets.token_urlsafe(18)}
                return "User %s added. %s" % (
                    n, "Key: " + users[n]["key"] if show_keys else "Key: see list in the app.")
            users[n] = {"type": "bot", "role": " ".join(a[3:]) or "general help"}
            return "Bot %s added." % n
        if cmd == "group" and len(a) >= 2:
            n = a[1].lower()
            if bad(n):
                return "Group name must be new: a-z 0-9 _"
            members = [m.lower() for m in a[2:]]
            unknown = [m for m in members if m not in users and m != "ava"]
            if unknown:
                return "Unknown: " + ", ".join(unknown)
            groups[n] = {"members": sorted(set(members + ["owner", "ava"]))}
            return "Group %s created." % n
        if cmd == "join" and len(a) == 3:
            g, m = a[1].lower(), a[2].lower()
            if g not in groups or (m not in users and m != "ava"):
                return "No such group or member."
            groups[g]["members"] = sorted(set(groups[g]["members"] + [m]))
            return "%s joined %s." % (m, g)
        if cmd == "remove" and len(a) == 2:
            n = a[1].lower()
            if groups.pop(n, None):
                d["msgs"].pop("g:" + n, None)
                return "Group %s removed." % n
            if users.pop(n, None):
                for g in groups.values():
                    g["members"] = [m for m in g["members"] if m != n]
                for c in [c for c in d["msgs"] if c.startswith("dm:") and n in c[3:].split("|")]:
                    del d["msgs"][c]
                return "%s removed." % n
            return "Not found."
        if cmd == "list":
            out = ["%s %s %s" % (v["type"], n, v.get("key", "") if show_keys else "")
                   for n, v in users.items()]
            out += ["group %s: %s" % (n, ", ".join(v["members"])) for n, v in groups.items()]
            return "\n".join(out) or "Nothing added yet."
    return HELP


def dm(a, b):
    return "dm:" + "|".join(sorted((a, b)))


def can_see(d, uid, chat):
    if chat.startswith("g:"):
        return uid in d["groups"].get(chat[2:], {}).get("members", [])
    if not chat.startswith("dm:"):
        return False
    p = chat[3:].split("|")
    return (len(p) == 2 and uid in p and chat == dm(*p)
            and all(x in ("owner", "ava") or x in d["users"] for x in p))


def add_message(d, chat, sender, text):
    items = d["msgs"].setdefault(chat, [])
    items.append({"id": d["next"], "from": sender, "text": text, "ts": int(time.time())})
    d["next"] += 1
    del items[:-300]


class AppChannel(Channel):
    name = "appchat"

    def __init__(self, owner_key, host, port):
        Channel.__init__(self)
        self.owner_key = owner_key
        self.inbox = queue.Queue()
        self.waiting = set()   # chats where an approval question is open
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, code, obj):
                body = json.dumps(obj, ensure_ascii=False).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def who(self):
                got = self.headers.get("Authorization", "")[7:].encode()
                if hmac.compare_digest(got, outer.owner_key.encode()):
                    return "owner"
                with db() as d:
                    for n, v in d["users"].items():
                        if v.get("key") and hmac.compare_digest(got, v["key"].encode()):
                            return n
                return None

            def do_GET(self):
                url = urlparse(self.path)
                q = {k: v[0] for k, v in parse_qs(url.query).items()}
                uid = self.who()
                if not uid:
                    return self.reply(401, {"error": "Wrong key"})
                if url.path == "/chats":
                    return self.reply(200, outer.chats(uid))
                if url.path == "/messages":
                    chat = q.get("chat", "")
                    after = q.get("after", "0")
                    after = int(after) if after.isdigit() else 0
                    with db() as d:
                        if not can_see(d, uid, chat):
                            return self.reply(403, {"error": "Not allowed"})
                        out = [m for m in d["msgs"].get(chat, []) if m["id"] > after]
                    return self.reply(200, {"messages": out})
                self.reply(404, {"error": "Not found"})

            def do_POST(self):
                try:
                    n = int(self.headers.get("Content-Length", "0"))
                    if not 0 < n <= 20000:
                        return self.reply(413, {"error": "Bad size"})
                    body = json.loads(self.rfile.read(n).decode("utf-8"))
                    text = str(body["text"]).strip()
                    chat = str(body.get("chat", ""))
                except (ValueError, KeyError, TypeError, AttributeError):
                    return self.reply(400, {"error": "Bad request"})
                uid = self.who()
                if not uid:
                    return self.reply(401, {"error": "Wrong key"})
                if self.path == "/admin":
                    if uid != "owner":
                        return self.reply(403, {"error": "Owner only"})
                    return self.reply(200, {"result": admin(text)})
                if self.path != "/send" or not text:
                    return self.reply(404, {"error": "Not found"})
                with db(save=True) as d:
                    if not can_see(d, uid, chat):
                        return self.reply(403, {"error": "Not allowed"})
                    add_message(d, chat, uid, text)
                outer.route(uid, chat, text)
                self.reply(200, {"ok": True})

        self.server = ThreadingHTTPServer((host, int(port)), H)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def chats(self, uid):
        with db() as d:
            ids = [] if uid == "ava" else [(dm(uid, "ava"), "ava", "agent")]
            for n, v in d["users"].items():
                if n != uid:
                    ids.append((dm(uid, n), n, v["type"]))
            if uid != "owner":
                ids.append((dm(uid, "owner"), "owner", "user"))
            ids += [("g:" + n, n, "group") for n, v in d["groups"].items()
                    if uid in v["members"]]
            out = []
            for cid, title, kind in ids:
                last = d["msgs"].get(cid, [])[-1:]
                out.append({"id": cid, "title": title, "type": kind,
                            "last": last[0]["text"][:60] if last else "",
                            "ts": last[0]["ts"] if last else 0})
        out.sort(key=lambda c: -c["ts"])
        return {"me": uid, "owner": uid == "owner", "chats": out}

    def route(self, uid, chat, text):
        """Decide whether AVA or a bot should answer this message."""
        with db() as d:
            if chat.startswith("g:"):
                members = d["groups"][chat[2:]]["members"]
            else:
                members = [x for x in chat[3:].split("|") if x != uid]
            bots = {n: v for n, v in d["users"].items() if v["type"] == "bot" and n in members}
        group = chat.startswith("g:")
        words = re.findall(r"@([A-Za-z0-9_]+)", text)
        words = [w.lower() for w in words]
        if uid == "owner" and chat in self.waiting:
            self.waiting.discard(chat)
            return self.inbox.put(Incoming(uid, chat, text, uid, not group))
        if "ava" in members and (not group or "ava" in words):
            clean = re.sub(r"(?i)@ava\b", "", text).strip()
            if clean:
                self.inbox.put(Incoming(uid, chat, clean, uid, not group))
        for name, info in bots.items():
            if not group or name in words:
                threading.Thread(target=self.bot_reply, args=(name, info, chat),
                                 daemon=True).start()

    def bot_reply(self, name, info, chat):
        from ..providers import pool
        with db() as d:
            past = d["msgs"].get(chat, [])[-12:]
        msgs = [{"role": "system", "content": "You are the chat bot '%s'. Your job: %s. "
                 "Reply shortly in the user's language. You have no tools." % (name, info["role"])}]
        for m in past:
            mine = m["from"] == name
            msgs.append({"role": "assistant" if mine else "user",
                         "content": m["text"] if mine else m["from"] + ": " + m["text"]})
        try:
            answer = str(pool.make_chat_fn()(msgs))
        except Exception as e:
            answer = "Could not answer (%s)" % type(e).__name__
        with db(save=True) as d:
            if can_see(d, name, chat):
                add_message(d, chat, name, answer)

    def poll(self, timeout):
        try:
            out = [self.inbox.get(timeout=timeout)]
        except queue.Empty:
            return []
        while not self.inbox.empty():
            out.append(self.inbox.get_nowait())
        return out

    def send(self, chat, text):
        if text.startswith("Approval needed."):
            self.waiting.add(chat)
        elif text.startswith("No reply"):
            self.waiting.discard(chat)
        with db(save=True) as d:
            add_message(d, chat, "ava", text)


def create(cfg):
    key = str(cfg.get("token", ""))
    if len(key) < 16:
        raise ValueError("first run: python -m ava.channels.appchat init")
    return AppChannel(key, cfg.get("host", "127.0.0.1"), cfg.get("port", 8788))


def setup():
    """Create the app settings once; anything already set is kept."""
    cfg = config.load()
    chans = dict(cfg.get("channels") or {})
    old = dict(chans.get(NAME) or {})
    sec = dict(old)
    sec.setdefault("token", secrets.token_urlsafe(24))
    sec.setdefault("host", "0.0.0.0")
    sec.setdefault("port", 8788)
    sec.setdefault("enabled", True)
    sec.setdefault("owner_ids", ["owner"])
    sec.setdefault("public", True)
    if sec != old:
        chans[NAME] = sec
        cfg["channels"] = chans
        config.save(cfg)
    return sec


def show(sec):
    ip = "127.0.0.1"
    if sec["host"] == "0.0.0.0":
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                ip = s.getsockname()[0]
        except OSError:
            pass
    print("AVA Chat app")
    print("  This device : http://127.0.0.1:%s" % sec["port"])
    if ip != "127.0.0.1":
        print("  Same Wi-Fi  : http://%s:%s" % (ip, sec["port"]))
    print("  Owner key   : %s" % sec["token"])


def start_with_agent():
    """Run the app server in the background while the agent runs."""
    sec = setup()
    if not sec["enabled"]:
        return
    try:
        socket.create_connection(("127.0.0.1", int(sec["port"])), 1).close()
    except OSError:
        with open(str(config.HOME / "appchat.log"), "a") as log:
            proc = subprocess.Popen(
                [sys.executable, "-m", "ava.gateway", "run", NAME],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                start_new_session=True)
        atexit.register(proc.terminate)
    show(sec)


def main():
    a = sys.argv[1:]
    if a[:1] == ["init"]:
        show(setup())
        return
    print(admin(" ".join(a)))


if __name__ == "__main__":
    main()
