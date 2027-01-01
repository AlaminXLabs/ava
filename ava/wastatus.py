"""WhatsApp: progress, neat answers, one connection, messages to the owner, monthly check."""
import fcntl
import json
import os
import shutil
import subprocess
import sys
import threading
import time

from .providers import openrouter as orr

LOCK = threading.Lock()
PING = ("ping", "/ping", "status", "/status", "আছো", "আছো?")


def show(text):
    print("[whatsapp] " + text, flush=True)


def old(path, seconds):
    try:
        return time.time() - path.stat().st_mtime > seconds
    except OSError:
        return True


def monthly_check(folder, tell):
    """The unofficial library: look for a newer version and known security problems."""
    def run(*cmd):
        try:
            return subprocess.run(cmd, cwd=str(folder), stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, timeout=120).stdout.decode().strip()
        except (OSError, subprocess.SubprocessError):
            return ""

    try:
        have = json.loads((folder / "node_modules/@whiskeysockets/baileys/package.json").read_text())["version"]
    except (OSError, ValueError, KeyError):
        return
    new = run("npm", "view", "@whiskeysockets/baileys", "version")
    try:
        holes = json.loads(run("npm", "audit", "--json"))["metadata"]["vulnerabilities"]["total"]
    except (ValueError, KeyError, TypeError):
        holes = "জানা যায়নি"
    tell("*মাসিক WhatsApp পরীক্ষা*\nএই পদ্ধতি অফিসিয়াল নয়।\nবসানো সংস্করণ: %s\n"
         "নতুন সংস্করণ: %s\nনিরাপত্তা সমস্যা: %s" % (have, new or "জানা যায়নি", holes))


def attach(bot):
    plain_send = bot.Bridge.send
    plain_get = bot.Bridge.get
    plain_approver = bot._approver
    plain_tell = bot._tell_owner
    plain_run = bot._run
    outbox = bot.DIR / "outbox"
    sent_times = []

    def numbers():
        cfg = bot.config.load().get("whatsapp") or {}
        return cfg.get("owner"), cfg.get("allowed") or []

    def my_number():
        owner, allowed = numbers()
        others = [n for n in allowed if n != owner]
        return others[0] if others else owner

    def send(self, to, text):
        with LOCK:
            plain_send(self, to, text)

    def tell_telegram(text):
        # the same notice is sent to Telegram only once until you pair again
        stamp = bot.DIR / "told"
        if "কোড" in text:
            plain_tell(text)
            stamp.unlink() if stamp.exists() else None
        elif not stamp.exists():
            stamp.touch()
            plain_tell(text)

    def background(bridge):
        for path in sorted(outbox.glob("*.json")) if outbox.is_dir() else []:
            try:
                data = json.loads(path.read_text())
                path.unlink()
                now = time.time()
                sent_times[:] = [t for t in sent_times if now - t < 3600]
                if data.get("to") in numbers()[1] and len(sent_times) < 20:
                    sent_times.append(now)
                    bridge.send(data["to"] + "@s.whatsapp.net", str(data.get("text", "")))
                    show("sent a message from AVA")
            except (OSError, ValueError, KeyError):
                pass

    def get(self, timeout):
        end = time.time() + timeout
        while True:
            event = plain_get(self, min(3, max(0.1, end - time.time())))
            if getattr(self, "linked", False):
                background(self)
            if event or time.time() >= end:
                break
        kind = event.get("type") if event else None
        if kind == "log":
            show(str(event.get("msg")))
        elif kind == "status" and event.get("msg") == "connected":
            self.linked = True
            owner = my_number()
            if owner and old(bot.DIR / "last_hello", 120):
                (bot.DIR / "last_hello").touch()
                self.send(owner + "@s.whatsapp.net",
                          "*Padma চালু হয়েছে*\nকাজ লিখে পাঠান। পরীক্ষা করতে ping লিখুন।")
            stamp = bot.DIR / "last_check"
            if owner and old(stamp, 30 * 86400):
                stamp.touch()
                threading.Thread(target=monthly_check, daemon=True, args=(
                    bot.DIR, lambda t: self.send(owner + "@s.whatsapp.net", t))).start()
        return event

    def approver(br, jid):
        inner = plain_approver(br, jid)

        def ask(tool, summary, level, reason):
            br.waiting = True
            try:
                return inner(tool, summary, level, reason)
            finally:
                br.waiting = False
        return ask

    def on_message(br, event, agents):
        jid, text = event.get("from"), event.get("text", "")
        show("received: %s" % text[:60])
        if text.strip().lower() in PING:
            br.send(jid, "Padma চালু আছে।")
            return
        began, steps, finished = time.time(), [], threading.Event()
        try:
            who = jid.split("@")[0].split(":")[0]
            agent = agents.get(who)
            if agent is None:
                agent = agents[who] = bot._make_agent(who)
            br.waiting = False
            agent.approver = approver(br, jid)
            if bot._command(br, jid, agent, text):
                return
            br.send(jid, "_পেয়েছি, কাজ করছি..._")

            def progress(message):
                show(message[:200])
                if message.startswith("->"):
                    steps.append(message)
                    br.send(jid, "*ধাপ %d*  %s" % (len(steps), message[2:].strip()[:200]))
                elif message.startswith("!! this step failed"):
                    br.send(jid, "_এই ধাপে সমস্যা, অন্যভাবে চেষ্টা করছি।_")

            def still_working():
                while not finished.wait(30):
                    if not br.waiting:
                        br.send(jid, "_এখনও কাজ চলছে (%d সেকেন্ড)_" % (time.time() - began))

            agent.on_event = progress
            threading.Thread(target=still_working, daemon=True).start()
            reply = agent.say(text)
            end = "শেষ: %d সেকেন্ড, %d ধাপ" % (time.time() - began, len(steps))
        except orr.ProviderError as error:
            reply, end = "AI মডেল থেকে উত্তর আসেনি: %s" % str(error)[:300], "কাজ হয়নি"
        except Exception as error:
            reply, end = "ভেতরে সমস্যা: %s: %s" % (type(error).__name__, error), "কাজ হয়নি"
        finally:
            finished.set()
        show("done in %ds, %d steps" % (time.time() - began, len(steps)))
        br.send(jid, "%s\n\n_%s_" % (reply, end))

    def run_once():
        bot.DIR.mkdir(parents=True, exist_ok=True)
        lock = open(str(bot.DIR / "lock"), "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            show("already running in another place; this one waits")
            fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            return plain_run()
        finally:
            lock.close()

    bot.Bridge.send, bot.Bridge.get = send, get
    bot.Bridge.waiting = False
    bot._on_message, bot._tell_owner, bot._run = on_message, tell_telegram, run_once


def main():
    """python -m ava.wastatus : see or change the numbers, or disconnect."""
    from . import config, whatsapp_bot as bot
    cfg = config.load()
    print("Now:", cfg.get("whatsapp") or "not set up")
    print("1) Change numbers\n2) Disconnect (pair again later)\n3) Exit")
    choice = input("Choose: ").strip()
    if choice == "1":
        ava = bot._digits(input("AVA's WhatsApp number (with 880): "))
        mine = bot._digits(input("Your number (Enter = same as AVA): "))
        if len(ava) < 8:
            return print("Wrong number. Nothing changed.")
        changed = (cfg.get("whatsapp") or {}).get("owner") != ava
        cfg["whatsapp"] = {"owner": ava, "allowed": [ava] + ([mine] if mine and mine != ava else [])}
        config.save(cfg)
        if changed:
            shutil.rmtree(str(bot.DIR / "session"), ignore_errors=True)
        print("Saved.")
    elif choice == "2":
        shutil.rmtree(str(bot.DIR / "session"), ignore_errors=True)
        print("Disconnected. Also remove it in WhatsApp > Linked devices.")


# POWER_REDACT
# a token sent in chat must not stay in the log
_show_all = show


def show(text):
    from .lessons import HIDE
    _show_all(HIDE.sub("***", str(text)))


# WORK_REDACT
_show_before_work = show


def show(text):
    import re
    _show_before_work(re.sub(r"((?:rtsps?|https?)://)[^/@\s]+@", r"\1***@", str(text)))


if __name__ == "__main__":
    main()
