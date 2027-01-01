"""WhatsApp to other people: report what really happened, never just "sent".

The message is put in a queue, a sender thread inside the running WhatsApp process hands it to the
bridge, and the bridge's answer comes back as a file in results/.
"""
import fcntl
import json
import os
import threading
import time

from .cronlib import HOME

DIR = HOME / "whatsapp"
QUEUE = DIR / "contacts_send"
RESULTS = DIR / "results"
WAIT = 30
NOW = threading.local()


def running():
    """Is the WhatsApp process alive? It holds a lock on whatsapp/lock."""
    try:
        with open(str(DIR / "lock"), "a") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return True
            fcntl.flock(f, fcntl.LOCK_UN)
    except OSError:
        pass
    return False


def write_result(ident, **data):
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / (str(ident) + ".json")
    try:
        old = json.loads(path.read_text())
    except (OSError, ValueError):
        old = {}
    old.update(data)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(old))
    temp.replace(path)


def result(ident):
    try:
        return json.loads((RESULTS / (str(ident) + ".json")).read_text())
    except (OSError, ValueError):
        return {}


def _queue(number, text):
    QUEUE.mkdir(parents=True, exist_ok=True)
    ident = str(time.time_ns())
    temp = QUEUE / (ident + ".tmp")
    temp.write_text(json.dumps({"to": number, "text": text, "id": ident}))
    temp.replace(QUEUE / (ident + ".json"))
    NOW.last = ident


def wait_for(ident, seconds):
    end = time.time() + seconds
    while True:
        r = result(ident)
        if r.get("state") in ("failed", "nowa") or r.get("receipt", 0) >= 3:
            return r
        if time.time() >= end or (r.get("state") == "sent" and time.time() >= end - seconds + 6):
            return r
        time.sleep(0.5)


def describe(number, r, alive=True):
    """-> (text for the tool result, one line for the owner)."""
    who = "+" + number
    if r.get("state") == "nowa":
        return "ERROR: %s has no WhatsApp; NOT sent" % who, "%s নম্বরে WhatsApp নেই, মেসেজ যায়নি।" % who
    if r.get("state") == "failed":
        why = str(r.get("why", ""))[:150]
        return "ERROR: sending failed, NOT sent: " + why, "%s-এ মেসেজ যায়নি: %s" % (who, why)
    if r.get("state") == "sent":
        if r.get("receipt", 0) >= 3:
            return "delivered to " + who, "%s-এ মেসেজ ডেলিভারি হয়েছে (দুই টিক)।" % who
        return ("accepted by WhatsApp for %s; delivery not confirmed yet" % who,
                "%s-এর মেসেজ WhatsApp সার্ভার নিয়েছে (এক টিক); ফোনে পৌঁছেছে কিনা এখনো নিশ্চিত নয়।" % who)
    if not alive:
        return ("ERROR: NOT sent. WhatsApp is not running; the message waits in the queue",
                "%s-এ মেসেজ যায়নি: WhatsApp চালু নেই। ava-run দিলে তখন যাবে।" % who)
    return ("ERROR: NOT confirmed. No answer from the WhatsApp connection for " + who,
            "%s-এ মেসেজ গেছে কিনা নিশ্চিত হওয়া যায়নি। WhatsApp সংযোগ দেখুন: python -m ava.wadelivery" % who)


def patch_start(wacontacts):
    plain = wacontacts.start

    def start(number, text, goal=""):
        NOW.last = None
        answer = plain(number, text, goal)
        if answer.startswith("ERROR") or not NOW.last:
            return answer
        clean = wacontacts.clean_number(number)
        alive = running()
        r = wait_for(NOW.last, WAIT) if alive else {}
        tool_text, line = describe(clean, r, alive)
        if not hasattr(NOW, "lines"):
            NOW.lines = []
        NOW.lines.append(line)
        return tool_text

    wacontacts._queue = _queue
    wacontacts.start = start


def send_waiting(bridge):
    from . import wastatus
    for path in sorted(QUEUE.glob("*.json")) if QUEUE.is_dir() else []:
        try:
            data = json.loads(path.read_text())
            path.unlink()
        except (OSError, ValueError):
            continue
        line = json.dumps({"type": "send", "to": data["to"] + "@s.whatsapp.net",
                           "text": "[AVA] " + data["text"], "id": data["id"]}, ensure_ascii=False)
        try:
            with wastatus.LOCK:
                bridge.proc.stdin.write(line + "\n")
                bridge.proc.stdin.flush()
            print("[whatsapp] sending to +%s" % data["to"], flush=True)
        except (OSError, ValueError) as error:
            write_result(data["id"], state="failed", why="bridge stopped: %s" % error)
        time.sleep(2)


def attach(bot):
    plain_init = bot.Bridge.__init__
    plain_get = bot.Bridge.get

    def pump(bridge):
        while bridge.proc.poll() is None:
            if getattr(bridge, "linked", False):
                try:
                    send_waiting(bridge)
                except Exception as error:  # the sender must keep running
                    print("[whatsapp] sender: %s" % error, flush=True)
            time.sleep(1)

    def init(self, *args, **kwargs):
        plain_init(self, *args, **kwargs)
        threading.Thread(target=pump, args=(self,), daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            kind, ident = event.get("type"), event.get("id")
            try:
                if kind == "sent" and ident:
                    write_result(ident, state="sent", key=event.get("msg"))
                    KEYS[event.get("msg")] = ident
                elif kind == "nowa" and ident:
                    write_result(ident, state="nowa")
                elif kind == "sendfail" and ident:
                    write_result(ident, state="failed", why=event.get("msg"))
                elif kind == "receipt" and event.get("msg") in KEYS:
                    write_result(KEYS[event["msg"]], receipt=int(event.get("status") or 0))
            except (OSError, ValueError, TypeError):
                pass
            self.q.put(event)
        self.q.put({"type": "exit"})

    bot.Bridge.__init__ = init
    bot.Bridge._read = _read
    bot.Bridge.get = plain_get


KEYS = {}


def main():
    """python -m ava.wadelivery : is WhatsApp running, what is waiting, last results."""
    print("WhatsApp:", "চালু" if running() else "বন্ধ (ava-run দিন)")
    print("সারিতে অপেক্ষায়:", len(list(QUEUE.glob("*.json"))) if QUEUE.is_dir() else 0)
    rows = sorted(RESULTS.glob("*.json"))[-5:] if RESULTS.is_dir() else []
    for path in rows:
        print(" ", time.strftime("%H:%M", time.localtime(int(path.stem) / 1e9)), result(path.stem))
    if not rows:
        print("এখনো কোনো পাঠানোর ফল নেই।")


if __name__ == "__main__":
    main()
