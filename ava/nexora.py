"""AVA inside the NEXORA messaging app, like a Telegram bot.

AVA signs in as an ordinary NEXORA account, so the app and its server are not changed.

    python -m ava.nexora setup            connect (server, account, your ID)
    python -m ava.nexora status           show AVA's ID and settings
    python -m ava.nexora allow NX-...     let a family member chat (no tools)
    python -m ava.nexora deny NX-...      take that back
    python -m ava.nexora off              disconnect
    python -m ava.nexora run              run (ava-run does this for you)
"""
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from . import config
from .core.channel import Channel, Gateway, Incoming

FOLDER = config.HOME / "nexora"
SETTINGS = FOLDER / "config.json"
STATE = FOLDER / "state.json"
INBOX = os.path.expanduser("~/share/inbox")
SEND_ROOTS = ("~/share", "/sdcard/Download", "~/storage/downloads")
BOT_IDS = ("NA-", "NB-", "NX-BOT", "NX-FATHER")
FILE = re.compile(r"\[file:([A-Za-z0-9_.-]+)\]\s*$")
LIMIT = 5 * 1024 * 1024
HELP = """AVA (NEXORA)
সাধারণ ভাষায় কাজ বলুন। আরও:
/newgroup নাম      নতুন গ্রুপ (আপনাকে যোগ করবে)
/channel নাম       নতুন চ্যানেল (AVA মালিক)
/join NG-...       চ্যানেল বা গ্রুপে যোগ
/post NG-... লেখা  সেখানে পোস্ট
/sendfile পথ       share বা Download থেকে ফাইল পাঠাবে
/learn             শেষ পাঠানো ফাইল থেকে শিখবে
/good  /bad        শেষ উত্তর ভালো বা খারাপ
/clear /lang /tools /skills /myid"""


class ApiError(OSError):
    def __init__(self, code, text):
        OSError.__init__(self, text)
        self.code = code


def load(path=None):
    try:
        data = json.loads((path or SETTINGS).read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data, path=None):
    path = path or SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with os.fdopen(os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(data, f, ensure_ascii=False)
    tmp.replace(path)


def safe_server(address):
    """https anywhere; plain http only on this phone or the home network."""
    if address.startswith("gh:"):
        return len(address[3:].split("/")) >= 3
    u = urllib.parse.urlparse(address)
    if u.scheme == "https":
        return bool(u.hostname)
    home = re.match(r"(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)", u.hostname or "")
    return u.scheme == "http" and bool(home)


class Api(object):
    def __init__(self, server, token=""):
        self.server, self.token = server.rstrip("/"), token
        self.link, self.link_at = "", 0.0

    def base(self):
        """gh:user/repo/path reads the current link from the repo's link.txt, as the app does."""
        if not self.server.startswith("gh:"):
            return self.server
        user, repo, path = self.server[3:].split("/", 2)
        if time.time() - self.link_at > 60:
            url = "https://raw.githubusercontent.com/%s/%s/HEAD/link.txt" % (user, repo)
            with urllib.request.urlopen(url, timeout=10) as r:
                link = r.read(500).decode("utf-8").strip()
            if not link.startswith("https://"):
                raise ApiError(0, "no server link found")
            self.link, self.link_at = link, time.time()
        return self.link + "/" + path

    def raw(self, path, data=None, kind=None):
        req = urllib.request.Request(self.base() + path, data=data, headers={"User-Agent": "AVA"})
        if self.token:
            req.add_header("Authorization", "Bearer " + self.token)
        if kind:
            req.add_header("Content-Type", kind)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read(LIMIT + 1024 * 1024)
        except urllib.error.HTTPError as e:
            raise ApiError(e.code, "server code %s" % e.code)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            raise ApiError(0, "no connection to the NEXORA server")
        return body

    def call(self, path, data=None):
        body = None if data is None else json.dumps(data).encode("utf-8")
        kind = None if data is None else "application/json; charset=utf-8"
        try:
            out = json.loads(self.raw(path, body, kind).decode("utf-8") or "{}")
        except ValueError:
            raise ApiError(0, "the server did not answer with data")
        return out if isinstance(out, dict) else {}


class Nexora(Channel):
    name = "nexora"
    max_len = 3000

    def __init__(self, cfg, api=None):
        Channel.__init__(self)
        self.cfg = cfg
        self.me = cfg["id"]
        self.api = api or Api(cfg["server"], cfg["token"])
        self.state = load(STATE)
        if self.state.get("me") != self.me:
            self.state = {"me": self.me, "last": {}, "ready": False, "sent": []}
        self.scanned = 0.0

    def _call(self, path, data=None):
        try:
            return self.api.call(path, data)
        except ApiError as e:
            if e.code != 401 or not self.cfg.get("password"):
                raise
        self.api.token = ""
        r = self.api.call("/login", {"id": self.me, "password": self.cfg["password"]})
        self.api.token = self.cfg["token"] = r["token"]
        save(dict(load(), token=r["token"]))
        return self.api.call(path, data)

    def addressed(self, text):
        """In groups AVA answers only when called, or when someone replies to its message."""
        low = text.lower()
        name = str(self.cfg.get("name") or "ava").lower()
        if low.startswith("/ask") or self.me.lower() in low:
            return True
        if re.search(r"(^|[\s@,])(%s|ava|আভা)($|[\s,:?!।])" % re.escape(name), low):
            return True
        if text.startswith("↪ "):
            quote = text[2:].split("\n")[0].strip()
            return len(quote) > 5 and any(quote in s for s in self.state.get("sent", []))
        return False

    def scan(self):
        if time.time() - self.scanned < 1:
            return []
        self.scanned = time.time()
        chats = self._call("/chats").get("chats") or []
        last = self.state["last"]
        if not self.state.get("ready"):      # first connect: old messages are not answered
            for c in chats:
                last[str(c.get("id"))] = int(c.get("n") or 0)
            self.state["ready"] = True
            save(self.state, STATE)
            return []
        out, changed = [], False
        for c in chats:
            peer, n = str(c.get("id") or ""), int(c.get("n") or 0)
            old = last.get(peer)
            if not re.match(r"^[A-Za-z0-9_-]+$", peer) or (old is not None and n <= old):
                continue
            rows = self._call("/chat/" + peer).get("messages") or []
            new = [m for m in rows if int(m.get("n") or 0) > (old or 0) and m.get("from") != self.me]
            last[peer] = max([n] + [int(m.get("n") or 0) for m in rows])
            changed = True
            group = peer.startswith("NG-")
            if old is None:                  # a chat seen for the first time
                new = [m for m in new[-(1 if group else 3):]
                       if time.time() - float(m.get("time") or 0) < 86400]
            for m in new:
                uid, text = str(m.get("from") or ""), str(m.get("text") or "").strip()
                if not uid or not text or uid.startswith(BOT_IDS):
                    continue
                if text.startswith("sticker:"):
                    continue
                if group and peer not in self.cfg.get("listen", []) and not self.addressed(text):
                    continue
                out.append(Incoming(uid, peer, text, str(m.get("name") or ""), not group))
        if changed:
            save(self.state, STATE)          # saved first, so nothing is answered twice
        return out

    def poll(self, timeout):
        end = time.time() + timeout
        while True:
            found = self.scan()
            if found or time.time() >= end:
                return found
            time.sleep(min(3.0, max(0.1, end - time.time())))

    def send(self, chat, text):
        self._call("/messages", {"to": chat, "text": text})
        self.state["sent"] = (self.state.get("sent", []) + [" ".join(text.split("\n")[:1])[:200]])[-40:]
        save(self.state, STATE)

    def typing(self, chat):
        try:
            self._call("/act", {"type": "typing", "peer": chat})
        except OSError:
            pass

    def download(self, text):
        """Save the file of a message into ~/share/inbox. -> path"""
        found = FILE.search(text)
        name = os.path.basename(text[:found.start()].replace("📎", "").strip()) or "file"
        name = re.sub(r"[^\w.\- ]", "_", name, flags=re.UNICODE)[-80:].lstrip(".") or "file"
        data = self.api.raw("/file/" + found.group(1))
        if len(data) > LIMIT:
            raise ApiError(0, "file is larger than 5 MB")
        os.makedirs(INBOX, exist_ok=True)
        path = os.path.join(INBOX, name)
        if os.path.exists(path):
            path = os.path.join(INBOX, "%d_%s" % (int(time.time()), name))
        with open(path, "wb") as f:
            f.write(data)
        return path

    def send_file(self, chat, path):
        real = os.path.realpath(os.path.expanduser(path.strip()))
        roots = [os.path.realpath(os.path.expanduser(r)) for r in SEND_ROOTS]
        if not any(real.startswith(r + os.sep) for r in roots):
            return "শুধু share বা Download ফোল্ডারের ফাইল পাঠানো যায়।"
        if not os.path.isfile(real) or os.path.getsize(real) > LIMIT:
            return "ফাইল নেই, অথবা ৫ MB-এর বেশি।"
        with open(real, "rb") as f:
            fid = json.loads(self.api.raw("/upload", f.read()).decode("utf-8"))["file"]
        self._call("/messages", {"to": chat, "text": "📎 %s\n[file:%s]" % (os.path.basename(real), fid)})
        return "পাঠালাম।"


class Bot(Gateway):
    """The owner's private chat gets the full agent. Everyone else gets plain chat only."""

    def __init__(self, channel, owners, **kw):
        Gateway.__init__(self, channel, owners, **kw)
        self.last_file = ""
        self.counts = {}
        self.told = set()

    def limited(self, key, most=20, window=600):
        now = time.time()
        recent = [t for t in self.counts.get(key, []) if now - t < window]
        self.counts[key] = recent + [now]
        return len(recent) >= most

    def plain(self, m, key):
        """A reply with no tools, files or memory of the owner."""
        from .providers import pool
        hist = self._history_for(key)[-12:]
        msgs = [{"role": "system", "content": "You are Padma, a helpful AI chat assistant in a "
                 "messaging app. Reply briefly in the user's language. You have no tools and no "
                 "private data."}] + hist
        msgs.append({"role": "user", "content": "%s: %s" % (m.name or m.uid, m.text[:2000])})
        answer = str(pool.make_chat_fn()(msgs))
        self._saver(key)((hist + [msgs[-1], {"role": "assistant", "content": answer}])[-30:])
        self._send(m.chat, answer)

    def owner_command(self, m, text):
        """-> reply text, or None when it is an ordinary request."""
        word, _, rest = text.partition(" ")
        word, rest, ch = word.lower(), rest.strip(), self.ch
        if word in ("/start", "/help"):
            return HELP
        if word in ("/good", "/bad"):
            from .intelligence import feedback
            return feedback.rate(word == "/good")
        if word == "/newgroup" and rest:
            gid = ch._call("/group", {"name": rest[:60]})["id"]
            ch._call("/member", {"group": gid, "id": m.uid})
            return "গ্রুপ তৈরি: %s\nসেখানে \"আভা ...\" লিখে ডাকুন।" % gid
        if word == "/channel" and rest:
            gid = ch._call("/act", {"type": "channel", "value": rest[:60]})["id"]
            return "চ্যানেল তৈরি: %s\nআপনি \"চ্যানেলে যোগ দিন\" থেকে এই আইডি দিন।" % gid
        if word == "/join" and rest:
            ch._call("/act", {"type": "join", "peer": rest.upper()})
            return "যোগ দিলাম: " + rest.upper()
        if word == "/post" and " " in rest:
            gid, body = rest.split(" ", 1)
            ch.send(gid.upper(), body.strip())
            return "পোস্ট করলাম।"
        if word == "/sendfile" and rest:
            return ch.send_file(m.chat, rest)
        if word == "/learn":
            if not self.last_file:
                return "আগে একটা ফাইল পাঠান।"
            try:
                from . import library
            except ImportError:
                return "Library update ইনস্টল করা নেই।"
            try:
                return str(library.add(self.last_file))
            except Exception as e:
                return "শেখা গেল না: %s" % str(e)[:200]
        return None

    def handle(self, m):
        try:
            self._route(m)
        except ApiError as e:
            self.errors += 1
            self._send(m.chat, "হলো না: %s" % e)
        except Exception as e:
            self.errors += 1
            self._send(m.chat, "সমস্যা: %s: %s" % (type(e).__name__, str(e)[:200]))

    def _route(self, m):
        owner = m.uid in self.owners
        if m.text.strip().lower() == "/myid":
            return self._send(m.chat, "আপনার আইডি: " + m.uid)
        if not m.private:
            if not self.limited("g:" + m.chat):
                self.ch.typing(m.chat)
                self.plain(m, "group:" + m.chat)
            return
        if owner:
            if FILE.search(m.text):
                self.last_file = self.ch.download(m.text)
                return self._send(m.chat, "ফাইল রাখলাম: %s\nশেখাতে লিখুন /learn" % self.last_file)
            reply = self.owner_command(m, m.text.strip())
            if reply is not None:
                return self._send(m.chat, reply)
            return Gateway.handle(self, m)
        if m.uid in self.ch.cfg.get("allowed", []):
            if not self.limited("u:" + m.uid):
                self.ch.typing(m.chat)
                self.plain(m, "public:" + m.uid)
        elif m.uid not in self.told:
            self.told.add(m.uid)
            self._send(m.chat, "এটা ব্যক্তিগত বট। আপনার আইডি %s মালিককে দিন।" % m.uid)


def ready():
    cfg = load()
    return bool(cfg.get("token") and cfg.get("id") and cfg.get("owners"))


def setup():
    old = load()
    print("NEXORA অ্যাপে যে সার্ভার ঠিকানা দিয়েছেন সেটাই দিন (https://... বা gh:user/repo/path)।")
    server = input("Server [%s]: " % old.get("server", "http://127.0.0.1:8080")).strip()
    server = (server or old.get("server", "http://127.0.0.1:8080")).rstrip("/")
    if not safe_server(server):
        print("এই ঠিকানা নেওয়া যাবে না। https লাগবে (http শুধু ফোন বা বাড়ির নেটওয়ার্কে)।")
        return 1
    print("1) AVA-র জন্য নতুন অ্যাকাউন্ট\n2) আগের অ্যাকাউন্টে লগইন (আইডি, পাসওয়ার্ড)\n"
          "3) BotFather-এর দেওয়া আইডি আর টোকেন")
    pick = input("Choose [1]: ").strip() or "1"
    from . import nexoraserver  # NEXORA_AUTOSERVER
    nexoraserver.ensure(server)
    api, password = Api(server), ""
    try:
        if pick == "1":
            name = input("AVA-র নাম [AVA]: ").strip() or "AVA"
            r = api.call("/register", {"name": name})
            uid, api.token = r["id"], r["token"]
            password = secrets.token_urlsafe(18)
            api.call("/password", {"password": password})
        elif pick == "2":
            uid = input("আইডি: ").strip().upper()
            password = input("পাসওয়ার্ড: ").strip()
            r = api.call("/login", {"id": uid, "password": password})
            api.token, name = r["token"], r.get("name") or "AVA"
        else:
            uid = input("বটের আইডি: ").strip().upper()
            api.token = input("টোকেন: ").strip()
            name = input("বটের নাম [AVA]: ").strip() or "AVA"
            api.call("/chats")
    except (OSError, KeyError) as e:
        print("হলো না:", e)
        return 1
    owner = input("আপনার নিজের আইডি (অ্যাপের প্রোফাইলে আছে, NX-...): ").strip().upper()
    if not re.match(r"^NX-[A-Z0-9_-]+$", owner) or owner == uid:
        print("আইডি ঠিক নয়। আবার setup চালান।")
        return 1
    save({"server": server, "id": uid, "token": api.token, "password": password, "name": name,
          "owners": [owner], "allowed": old.get("allowed", []), "listen": old.get("listen", [])})
    print("\nহয়ে গেছে। AVA-র আইডি: %s" % uid)
    print("১) ava-run চালান।  ২) অ্যাপে ✎ > নতুন চ্যাট > %s লিখে \"হাই\" পাঠান।" % uid)
    return 0


def run():
    cfg = load()
    if not ready():
        print("Run first: python -m ava.nexora setup")
        return 1
    channel = Nexora(cfg)
    bot = Bot(channel, cfg["owners"])
    print("NEXORA is connected as %s" % channel.me, flush=True)
    try:
        bot.run()
    except KeyboardInterrupt:
        pass
    return 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else "status"
    if cmd == "setup":
        return setup()
    if cmd == "run":
        return run()
    cfg = load()
    if cmd in ("allow", "deny", "listen", "unlisten") and len(a) == 2 and cfg:
        key = "allowed" if cmd in ("allow", "deny") else "listen"
        rows = [x for x in cfg.get(key, []) if x != a[1].upper()]
        cfg[key] = rows + ([a[1].upper()] if cmd in ("allow", "listen") else [])
        save(cfg)
        print("OK. Restart ava-run.")
        return 0
    if cmd == "off":
        for path in (SETTINGS, STATE):
            if path.exists():
                path.unlink()
        print("NEXORA disconnected.")
        return 0
    if cmd == "status":
        if not ready():
            print("Not connected. Run: python -m ava.nexora setup")
        else:
            print("AVA id: %s\nOwner: %s\nServer: set\nFamily allowed: %s\nGroups where AVA answers "
                  "everything: %s" % (cfg["id"], ", ".join(cfg["owners"]),
                                      ", ".join(cfg.get("allowed", [])) or "none",
                                      ", ".join(cfg.get("listen", [])) or "none"))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
