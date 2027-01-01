"""WhatsApp for AVA (unofficial): a small Node bridge (Baileys) + this."""
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import config, grants
from .core.agent import Agent
from .providers import openrouter as orr
from .providers import pool

DIR = config.HOME / "whatsapp"
BRIDGE = DIR / "bridge.mjs"
HIST = config.HOME / "whatsapp_history.json"
PREFIX = "[AVA] "
CHUNK = 3500


def _digits(s):
    return "".join(c for c in str(s) if c.isdigit())


def _hist_all():
    try:
        d = json.loads(HIST.read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _hist_for(who):
    h = _hist_all().get(who, [])
    return [m for m in h if isinstance(m, dict) and "role" in m
            and "content" in m]


def _saver(who):
    def save(history):
        data = _hist_all()
        data[who] = history[-200:]
        config.HOME.mkdir(parents=True, exist_ok=True)
        tmp = HIST.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False))
        os.chmod(str(tmp), 0o600)
        tmp.replace(HIST)
    return save


class Bridge(object):
    def __init__(self, owner, allowed):
        cmd = os.environ.get("AVA_WA_BRIDGE_CMD")
        if cmd:
            argv = cmd.split()
        else:
            argv = ["node", str(BRIDGE), owner, ",".join(allowed)]
        self.proc = subprocess.Popen(
            argv, cwd=str(DIR) if DIR.exists() else None,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            universal_newlines=True, encoding="utf-8", bufsize=1)
        self.q = queue.Queue()
        t = threading.Thread(target=self._read)
        t.daemon = True
        t.start()

    def _read(self):
        for line in self.proc.stdout:
            try:
                self.q.put(json.loads(line))
            except ValueError:
                pass
        self.q.put({"type": "exit"})

    def get(self, timeout):
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def send(self, to, text):
        text = text or "(empty)"
        for i in range(0, len(text), CHUNK):
            part = PREFIX + text[i:i + CHUNK]
            cmd = {"type": "send", "to": to, "text": part}
            line = json.dumps(cmd, ensure_ascii=False)
            try:
                self.proc.stdin.write(line + "\n")
                self.proc.stdin.flush()
            except (OSError, ValueError):
                return

    def stop(self):
        try:
            self.proc.terminate()
        except OSError:
            pass


def _approver(br, jid):
    def approver(tool, summary, level, reason):
        tag = "DANGEROUS! " if level == "danger" else ""
        br.send(jid, "Approval needed. %s%s\n%s: %s\n"
                "Reply YES to run. Anything else cancels (waits 2 min)."
                % (tag, reason, tool, summary[:600]))
        end = time.time() + 120
        while time.time() < end:
            ev = br.get(5)
            if not ev:
                continue
            if ev.get("type") == "exit":
                return False
            if ev.get("type") == "message" and ev.get("from") == jid:
                return ev.get("text", "").strip().lower() in ("yes", "y", "ha", "হ্যাঁ", "হ্যা", "হা")
        br.send(jid, "No reply, cancelled.")
        return False
    return grants.wrap("whatsapp", approver)


def _event(br, jid, msg):
    if msg.startswith(("->", "!!", "plan:")):
        br.send(jid, "[tool] " + msg[:300])


def _make_agent(who):
    c = config.load()
    o = c["openrouter"]
    return Agent(o["api_key"], o["model"], history=_hist_for(who),
                 language=c["language"], on_change=_saver(who),
                 chat_fn=pool.make_chat_fn())


def _command(br, jid, agent, text):
    t = text.strip()
    if t in ("/start", "/help"):
        br.send(jid, "AVA ready. Send a task or question.\n"
                "/clear reset memory\n/lang bn|en reply language\n"
                "/model show model")
        return True
    if t == "/clear":
        agent.clear()
        br.send(jid, "Memory cleared.")
        return True
    if t == "/model":
        br.send(jid, agent.model)
        return True
    if t.startswith("/lang"):
        parts = t.split()
        if len(parts) == 2 and parts[1] in ("bn", "en"):
            cfg = config.load()
            cfg["language"] = parts[1]
            config.save(cfg)
            agent.set_language(parts[1])
            br.send(jid, "Language set to " + parts[1])
        else:
            br.send(jid, "Use: /lang bn  or  /lang en")
        return True
    return False


def _on_message(br, ev, agents):
    jid, text = ev.get("from"), ev.get("text", "")
    who = jid.split("@")[0].split(":")[0]
    agent = agents.get(who)
    if agent is None:
        agent = _make_agent(who)
        agents[who] = agent
    agent.approver = _approver(br, jid)
    agent.on_event = lambda msg: _event(br, jid, msg)
    if _command(br, jid, agent, text):
        return
    try:
        reply = agent.say(text)
    except orr.ProviderError as e:
        reply = "Provider error: %s" % e
    br.send(jid, reply)


def _setup():
    print("WhatsApp setup. This is UNOFFICIAL (WhatsApp Web protocol).")
    print("WhatsApp can ban a number that uses it; prefer a spare number.")
    owner = _digits(input("Number AVA will use, with country code "
                          "(digits only, e.g. 8801XXXXXXXXX): "))
    if len(owner) < 8:
        print("That number looks wrong. Stopped.")
        return 1
    more = input("Your own number allowed to command AVA "
                 "[Enter = same number, you message yourself]: ")
    allowed = [_digits(owner)]
    if _digits(more):
        allowed.append(_digits(more))
    cfg = config.load()
    cfg["whatsapp"] = {"owner": owner, "allowed": allowed}
    config.save(cfg)
    grants.setup_prompt("whatsapp")
    print("Saved. Start with: ava-whatsapp run")
    return 0


def _run():
    cfg = config.load()
    w = cfg.get("whatsapp") or {}
    if not w.get("owner"):
        print("Run first: ava-whatsapp setup")
        return 1
    if not os.environ.get("AVA_WA_BRIDGE_CMD") and not (
            BRIDGE.exists() and (DIR / "node_modules").exists()):
        print("Bridge not installed. See the install steps for WhatsApp.")
        return 1
    if not pool.providers(cfg):
        print("Run first: ava setup  (or: ava provider add)")
        return 1
    os.chdir(str(Path.home()))
    br = Bridge(w["owner"], w.get("allowed") or [w["owner"]])
    print("WhatsApp bridge starting. Stop: Ctrl+C")
    agents = {}
    try:
        while True:
            ev = br.get(30)
            if ev is None:
                if br.proc.poll() is not None:
                    break
                continue
            kind = ev.get("type")
            if kind == "pair":
                print("\nPAIRING CODE: %s" % ev.get("code"))
                print("Phone: WhatsApp > Linked devices > Link a device >")
                print("'Link with phone number instead' > type the code.")
            elif kind == "status":
                print("[whatsapp] %s" % ev.get("msg"))
            elif kind == "error":
                print("[whatsapp error] %s" % ev.get("msg"))
            elif kind == "exit":
                print("Bridge stopped.")
                break
            elif kind == "message":
                _on_message(br, ev, agents)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        br.stop()
    return 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["setup"]:
        return _setup()
    if a[:1] == ["run"]:
        return _run()
    if a[:1] == ["status"]:
        w = config.load().get("whatsapp") or {}
        print(json.dumps(w) if w else "not set up")
        print("permission:", grants.get("whatsapp"))
        return 0
    print("usage: ava-whatsapp setup | run | status")
    return 1



# PAIR_TO_TELEGRAM: show the pairing code in the Telegram chat
def _tell_owner(text):
    from .providers import telegram as tg
    t = config.load().get("telegram") or {}
    for uid in t.get("allowed_user_ids") or []:
        try:
            tg.send_message(t.get("token"), uid, text)
        except tg.TelegramError:
            pass


_plain_get = Bridge.get


def _get(self, timeout):
    ev = _plain_get(self, timeout)
    if ev and ev.get("type") == "pair":
        stamp = DIR / "last_pair"
        if not stamp.exists() or time.time() - stamp.stat().st_mtime > 20:
            stamp.touch()
            _tell_owner("WhatsApp কোড: %s\nWhatsApp > Linked devices > Link a device > "
                        "Link with phone number > কোডটা লিখুন।" % ev.get("code"))
    elif ev and ev.get("type") == "status" and ev.get("msg") == "connected":
        _tell_owner("✅ WhatsApp যুক্ত হয়েছে। নিজের নম্বরে মেসেজ দিয়ে কাজ বলুন।")
    return ev


Bridge.get = _get

# WA_STATUS
from . import wastatus as _wastatus
_wastatus.attach(sys.modules[__name__])

# WA_CONTACTS
from . import wacontacts as _wacontacts
_wacontacts.attach(sys.modules[__name__])

# WA_VOICE
from . import wavoice as _wavoice
_wavoice.attach(sys.modules[__name__])

# WA_PANEL
from . import wapanel as _wapanel
_wapanel.attach(sys.modules[__name__])

# WA_FILES
from . import fileinput as _fileinput
_fileinput.attach_whatsapp(sys.modules[__name__])


# WA_DELIVERY
from . import wadelivery as _wadelivery
_wadelivery.attach(sys.modules[__name__])


# WA_LIVE
from . import walive as _walive
_walive.attach(sys.modules[__name__])


# ONE_CHAT
from . import continuity as _one_chat
_one_chat.one_chat(sys.modules[__name__])


if __name__ == "__main__":
    sys.exit(main())
