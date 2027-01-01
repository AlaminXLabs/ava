"""WhatsApp keeps listening while AVA works, and no message is lost on a restart."""
import json
import os
import queue
import threading
import time

PING = ("ping", "/ping", "status", "/status", "আছো", "আছো?")


class Front(object):
    """What a running job sees as the bridge: approvals come through its own queue."""

    def __init__(self, live):
        self.__dict__["live"] = live
        self.__dict__["waiting"] = False

    def __getattr__(self, name):
        return getattr(self.live.bridge, name)

    def send(self, to, text):
        if str(text).startswith("Approval needed"):
            self.live.asking = to
        elif str(text) == "No reply, cancelled.":
            self.live.asking = None
        self.live.bridge.send(to, text)

    def get(self, timeout):
        try:
            return self.live.answers.get(timeout=timeout)
        except queue.Empty:
            return None


class Live(object):
    def __init__(self, folder, plain):
        self.folder, self.plain = folder / "inbox", plain
        self.jobs, self.answers = queue.Queue(), queue.Queue()
        self.asking = self.bridge = self.worker = None
        self.busy, self.replayed, self.agents = False, False, {}

    def start(self, bridge):
        self.bridge = bridge
        if self.worker is None:
            self.worker = threading.Thread(target=self.work, daemon=True)
            self.worker.start()

    def keep(self, event):
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / ("%d.json" % time.time_ns())
        path.write_text(json.dumps(event, ensure_ascii=False), encoding="utf-8")
        os.chmod(str(path), 0o600)
        return path

    def receive(self, br, event, agents):
        self.start(br)
        self.agents = agents
        jid, text = event.get("from"), str(event.get("text", ""))
        if self.asking == jid:
            self.asking = None
            self.answers.put(dict(event, type="message"))
        elif text.strip().lower() in PING:
            br.send(jid, "Padma চালু আছে।" + (" আগের একটা কাজ চলছে।" if self.busy else ""))
        else:
            path = self.keep(event)
            if self.busy or not self.jobs.empty():
                br.send(jid, "_আগের কাজটা চলছে, এটা সারিতে রাখলাম।_")
            self.jobs.put((event, path))

    def work(self):
        while True:
            event, path = self.jobs.get()
            self.busy = True
            try:
                started = path.with_suffix(".started")
                path.replace(started)
                self.plain(Front(self), event, self.agents)
                started.unlink()
            except Exception as error:  # one bad message must not stop the listener
                print("[whatsapp] job failed: %s: %s" % (type(error).__name__, error), flush=True)
                try:
                    self.bridge.send(event.get("from"), "ভেতরে সমস্যা: %s" % str(error)[:200])
                    path.with_suffix(".started").unlink()
                except OSError:
                    pass
            finally:
                self.busy = False
                self.asking = None

    def replay(self, bridge):
        """After a restart: waiting messages run, a half-done one is only reported."""
        if self.replayed:
            return
        self.replayed = True
        self.start(bridge)
        if not self.folder.is_dir():
            return
        for path in sorted(self.folder.glob("*.started")):
            try:
                event = json.loads(path.read_text(encoding="utf-8"))
                path.unlink()
                bridge.send(event["from"], "রিস্টার্টের কারণে এই কাজটা মাঝপথে থেমে গিয়েছিল, দরকার হলে "
                                           "আবার লিখুন: " + str(event.get("text", ""))[:200])
            except (OSError, ValueError, KeyError):
                pass
        for path in sorted(self.folder.glob("*.json")):
            try:
                self.jobs.put((json.loads(path.read_text(encoding="utf-8")), path))
            except (OSError, ValueError):
                pass


def attach(bot):
    live = Live(bot.DIR, bot._on_message)
    plain_get = bot.Bridge.get

    def get(self, timeout):
        event = plain_get(self, timeout)
        if event and event.get("type") == "status" and event.get("msg") == "connected":
            live.replay(self)
        return event

    bot.Bridge.get = get
    bot._on_message = live.receive
    bot.LIVE = live
