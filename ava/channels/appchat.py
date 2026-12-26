"""AVA Chat: server for the Android app (users, bots, groups)."""
import atexit
import base64
import contextlib
import fcntl
import hmac
import json
import os
import queue
import re
import secrets
import shutil
import signal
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
APK_LINK = "https://github.com/AlaminXLabs/ava/releases/latest/download/AvaChat.apk"
DESCRIPTION = "AVA Chat Android app, install: " + APK_LINK
URL_FILE = config.HOME / "appchat_url.txt"
HELP = ("add user NAME | add bot NAME ROLE | group NAME [members] | "
        "channel NAME [members] | join GROUP NAME | remove NAME | list")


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
            return (not re.fullmatch(r"[^\s|@:/#?&,.!।]{2,30}", n)
                    or n in ("ava", "owner", "botfather", "groupfather")
                    or n in users or n in groups)

        if cmd == "add" and len(a) >= 3 and a[1] in ("user", "bot"):
            n = a[2].lower()
            if bad(n):
                return "নামটা নতুন হতে হবে, ২-৩০ অক্ষর, ফাঁকা জায়গা ছাড়া"
            if a[1] == "user":
                users[n] = {"type": "user", "key": secrets.token_urlsafe(18)}
                return "User %s added. %s" % (
                    n, "Key: " + users[n]["key"] if show_keys else "Key: see list in the app.")
            users[n] = {"type": "bot", "role": " ".join(a[3:]) or "general help"}
            return "Bot %s added." % n
        if cmd in ("group", "channel") and len(a) >= 2:
            n = a[1].lower()
            if bad(n):
                return "গ্রুপের নামটা নতুন হতে হবে"
            members = [m.lower() for m in a[2:]]
            unknown = [m for m in members if m not in users and m != "ava"]
            if unknown:
                return "Unknown: " + ", ".join(unknown)
            groups[n] = {"members": sorted(set(members + ["owner", "ava"])),
                         "channel": cmd == "channel"}
            return "%s %s created." % (cmd.title(), n)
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
            and (uid == "owner" or not {"botfather", "groupfather"} & set(p))
            and all(x in ("owner", "ava", "botfather", "groupfather")
                    or x in d["users"] for x in p))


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
        self.status = {}       # chat -> (what is happening, time)
        self.seen = {}         # user -> time of last request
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
                from . import calls
                if calls.http(self, url, False):
                    return
                q = {k: v[0] for k, v in parse_qs(url.query).items()}
                uid = self.who()
                if not uid:
                    return self.reply(401, {"error": "Wrong key"})
                outer.seen[uid] = time.time()
                if url.path == "/chats":
                    return self.reply(200, outer.chats(uid))
                if url.path == "/messages":
                    chat = q.get("chat", "")
                    after = q.get("after", "0")
                    after = int(after) if after.isdigit() else 0
                    with db() as d:
                        if not can_see(d, uid, chat):
                            return self.reply(403, {"error": "Not allowed"})
                        items = d["msgs"].get(chat, [])
                        out = [m for m in items if m["id"] > after]
                        marks = d.get("read", {}).get(chat, {})
                        read = max([v for k, v in marks.items() if k != uid] or [0])
                        info = outer.info(d, uid, chat)
                    if items:
                        outer.mark_read(chat, uid)
                    info.update(messages=out, read=read)
                    return self.reply(200, info)
                self.reply(404, {"error": "Not found"})

            def do_POST(self):
                from . import calls
                if calls.http(self, urlparse(self.path), True):
                    return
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
                    if (uid != "owner" and chat.startswith("g:")
                            and d["groups"][chat[2:]].get("channel")):
                        return self.reply(403, {"error": "Only the owner can post in a channel"})
                    add_message(d, chat, uid, text)
                outer.route(uid, chat, text)
                self.reply(200, {"ok": True})

        self.server = ThreadingHTTPServer((host, int(port)), H)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def set_status(self, chat, text):
        if text:
            self.status[chat] = (text, time.time())
        else:
            self.status.pop(chat, None)

    def mark_read(self, chat, who):
        """Remember the last message this person, bot or AVA has seen."""
        with db() as d:
            items = d["msgs"].get(chat)
            if not items or d.get("read", {}).get(chat, {}).get(who) == items[-1]["id"]:
                return
        with db(save=True) as d:
            items = d["msgs"].get(chat)
            if items:
                d.setdefault("read", {}).setdefault(chat, {})[who] = items[-1]["id"]

    def info(self, d, uid, chat):
        """Live state of one chat: status text, online, member count."""
        text, since = self.status.get(chat, ("", 0))
        if time.time() - since > 600:
            text = ""
        if chat.startswith("g:"):
            members = d["groups"].get(chat[2:], {}).get("members", [])
            return {"status": text, "online": True, "members": len(members)}
        other = next((x for x in chat[3:].split("|") if x != uid), uid)
        online = (other in ("ava", "botfather", "groupfather") or d["users"].get(other, {}).get("type") == "bot"
                  or time.time() - self.seen.get(other, 0) < 20)
        return {"status": text, "online": online, "members": 0}

    def typing(self, chat):
        self.mark_read(chat, "ava")
        self.set_status(chat, "👀 পড়েছে, ভাবছে…")

    def chats(self, uid):
        with db() as d:
            ids = [] if uid == "ava" else [(dm(uid, "ava"), "ava", "agent")]
            for n, v in d["users"].items():
                if n != uid:
                    ids.append((dm(uid, n), n, v["type"]))
            if uid == "owner":
                ids += [(dm(uid, f), f, "father") for f in ("botfather", "groupfather")]
            if uid != "owner":
                ids.append((dm(uid, "owner"), "owner", "user"))
            ids += [("g:" + n, n, "group") for n, v in d["groups"].items()
                    if uid in v["members"]]
            out = []
            for cid, title, kind in ids:
                last = d["msgs"].get(cid, [])[-1:]
                item = self.info(d, uid, cid)
                item.update(id=cid, title=title, type=kind,
                            last=last[0]["text"][:60] if last else "",
                            mid=last[0]["id"] if last else 0,
                            sender=last[0]["from"] if last else "",
                            text=last[0]["text"][:1000] if last else "",
                            ts=last[0]["ts"] if last else 0)
                out.append(item)
        out.sort(key=lambda c: -c["ts"])
        return {"me": uid, "owner": uid == "owner", "chats": out}

    def route(self, uid, chat, text):
        """Decide whether AVA or a bot should answer this message."""
        from . import calls, fathers
        if fathers.handle(self, uid, chat, text):
            return
        if text.strip().lower() == "/call":
            return calls.start(self, chat, uid)
        order = re.match(r"(?is)\s*(?:@ava\s+)?/(talk|stop)\b(.*)", text)
        if order and uid == "owner":
            from . import _talk
            reply = (_talk.start(chat, order.group(2)) if order.group(1).lower() == "talk"
                     else _talk.stop(chat))
            return self.send(chat, reply)
        with db() as d:
            if chat.startswith("g:"):
                members = d["groups"][chat[2:]]["members"]
            else:
                members = [x for x in chat[3:].split("|") if x != uid]
            bots = {n: v for n, v in d["users"].items() if v["type"] == "bot" and n in members}
        group = chat.startswith("g:")
        if d["users"].get(uid, {}).get("type") == "bot":
            return
        words = re.findall(r"@([^\s|@:/#?&,.!।]+)", text)
        words = [w.lower() for w in words]
        if uid == "owner" and chat in self.waiting:
            self.waiting.discard(chat)
            self.set_status(chat, "⏳ কাজ করছে…")
            return self.inbox.put(Incoming(uid, chat, text, uid, not group))
        if "ava" in members and (not group or "ava" in words):
            clean = re.sub(r"(?i)@ava\b", "", text).strip()
            if clean:
                if not clean.startswith("/"):
                    self.set_status(chat, "⏳ পৌঁছেছে, অপেক্ষায়…")
                self.inbox.put(Incoming(uid, chat, clean, uid, not group))
        for name, info in bots.items():
            if info.get("external"):
                continue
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
        self.mark_read(chat, name)
        self.set_status(chat, "✍️ %s লিখছে…" % name)
        try:
            answer = str(pool.make_chat_fn()(msgs))
        except Exception as e:
            answer = "Could not answer (%s)" % type(e).__name__
        with db(save=True) as d:
            if can_see(d, name, chat):
                add_message(d, chat, name, answer)
        self.set_status(chat, "")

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
            self.set_status(chat, "✋ আপনার অনুমতির অপেক্ষায়")
        elif text.startswith("[tool] "):
            self.set_status(chat, "🔧 " + " ".join(text[7:].split())[:60])
        else:
            self.set_status(chat, "")
            if text.startswith("No reply"):
                self.waiting.discard(chat)
        self.mark_read(chat, "ava")
        with db(save=True) as d:
            add_message(d, chat, "ava", text)


def public_url():
    try:
        return URL_FILE.read_text().strip()
    except OSError:
        return ""


def publish_url(url):
    """Write the current address to the 'app-url' branch of your repo, so the
    app can always find the server with the same text: github:USER/ava"""
    from ..providers import github as gh
    g = config.load().get("github") or {}
    token = g.get("token")
    if not token:
        print("appchat: run 'ava github' to get a permanent app address", flush=True)
        return
    repo = "/repos/%s/ava" % g["user"]
    try:
        try:
            gh._request(token, "GET", repo + "/git/ref/heads/app-url")
        except gh.GitHubError:
            main = gh._request(token, "GET", repo)["default_branch"]
            sha = gh._request(token, "GET", repo + "/git/ref/heads/" + main)["object"]["sha"]
            gh._request(token, "POST", repo + "/git/refs",
                        {"ref": "refs/heads/app-url", "sha": sha})
        body = {"message": "AVA Chat address", "branch": "app-url",
                "content": base64.b64encode(url.encode()).decode()}
        try:
            body["sha"] = gh._request(
                token, "GET", repo + "/contents/app_url.txt?ref=app-url")["sha"]
        except gh.GitHubError:
            pass
        gh._request(token, "PUT", repo + "/contents/app_url.txt", body)
        print("appchat: permanent app address: github:%s/ava" % g["user"], flush=True)
    except (gh.GitHubError, KeyError) as e:
        print("appchat: could not save the address on GitHub: %s" % e, flush=True)


def start_tunnel(port, sec):
    """A public https address: your own domain, or a free quick tunnel."""
    if not shutil.which("cloudflared"):
        print("appchat: cloudflared not found. Run: pkg install cloudflared", flush=True)
        return
    own = sec.get("tunnel_token")
    args = ["run", "--token", own] if own else ["--url", "http://127.0.0.1:%d" % port]
    proc = subprocess.Popen(["cloudflared", "tunnel", "--no-autoupdate"] + args,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            universal_newlines=True)
    if own:
        URL_FILE.write_text(sec.get("domain", ""))

    def pump():
        for line in proc.stdout:
            m = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", line)
            if m:
                URL_FILE.write_text(m.group(0))
                print("appchat: internet address %s" % m.group(0), flush=True)
                try:
                    from ..wa_cloud import tell   # also sends it to your Telegram
                    tell("AVA Chat: " + m.group(0))
                except Exception:
                    pass
                publish_url(m.group(0))
        URL_FILE.unlink() if URL_FILE.exists() else None

    def stop():
        proc.terminate()
        if URL_FILE.exists():
            URL_FILE.unlink()

    atexit.register(stop)
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    threading.Thread(target=pump, daemon=True).start()


def create(cfg):
    key = str(cfg.get("token", ""))
    if len(key) < 16:
        raise ValueError("first run: ava app setup")
    ch = AppChannel(key, cfg.get("host", "127.0.0.1"), cfg.get("port", 8788))
    if cfg.get("tunnel"):
        start_tunnel(ch.port, cfg)
    from . import _talk
    _talk.run_forever(ch)
    return ch


def store(sec):
    cfg = config.load()
    chans = dict(cfg.get("channels") or {})
    chans[NAME] = sec
    cfg["channels"] = chans
    config.save(cfg)


def setup():
    """Create the app settings once; anything already set is kept."""
    old = dict((config.load().get("channels") or {}).get(NAME) or {})
    sec = dict(old)
    sec.setdefault("token", secrets.token_urlsafe(24))
    sec.setdefault("host", "0.0.0.0")
    sec.setdefault("port", 8788)
    sec.setdefault("enabled", True)
    sec.setdefault("owner_ids", ["owner"])
    sec.setdefault("public", True)
    if sec != old:
        store(sec)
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
    print("  Install     : %s" % APK_LINK)
    if public_url():
        print("  Internet    : %s" % public_url())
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
        if URL_FILE.exists():
            URL_FILE.unlink()
        with open(str(config.HOME / "appchat.log"), "a") as log:
            proc = subprocess.Popen(
                [sys.executable, "-m", "ava.gateway", "run", NAME],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                start_new_session=True)
        atexit.register(proc.terminate)
        if sec.get("tunnel") and shutil.which("cloudflared"):
            print("Cloudflare address...")
            for _ in range(60):
                if public_url():
                    break
                time.sleep(0.5)
    show(sec)


def stop_server():
    if shutil.which("pkill"):
        subprocess.run(["pkill", "-f", "ava.gateway run " + NAME])


def yes(question):
    try:
        return input(question + " (y/n): ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def command(args):
    """ava app setup | run | link | remove"""
    sub = args[0] if args else ""
    if sub == "setup":
        from .. import grants
        sec = setup()
        sec["enabled"] = True
        grants.setup_prompt(NAME)
        print("\nInstall the app: " + APK_LINK)
        # Cloudflare is asked last
        sec["tunnel"] = yes("\nUse Cloudflare so the app works from anywhere?")
        sec["host"] = "127.0.0.1" if sec["tunnel"] else "0.0.0.0"
        if sec["tunnel"] and not shutil.which("cloudflared") and shutil.which("pkg"):
            subprocess.run(["pkg", "install", "-y", "cloudflared"])
        if sec["tunnel"] and not shutil.which("cloudflared"):
            print("cloudflared is not installed. Install it, then start AVA.")
        store(sec)
        stop_server()
        show(sec)
        print("Now start: ava chat  (or: ava run)")
        return 0
    if sub == "domain" and len(args) == 3 and args[1].startswith("https://"):
        sec = setup()
        sec.update(enabled=True, tunnel=True, host="127.0.0.1",
                   domain=args[1], tunnel_token=args[2])
        store(sec)
        stop_server()
        print("Saved. Permanent address: " + args[1])
        return 0
    if sub == "run":
        from ..gateway import cmd_run
        show(setup())
        return cmd_run([NAME])
    if sub == "link":
        show(setup())
        return 0
    if sub == "remove":
        sec = setup()
        sec.update(enabled=False, tunnel=False)
        store(sec)
        stop_server()
        print("AVA Chat app turned off.")
        return 0
    print("Use: ava app setup | run | link | domain https://ADDRESS TUNNEL_TOKEN | remove")
    return 0 if not sub else 1


def main():
    a = sys.argv[1:]
    if a[:1] == ["init"]:
        show(setup())
        return
    print(admin(" ".join(a)))


if __name__ == "__main__":
    main()
