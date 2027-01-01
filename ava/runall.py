"""ava-run: one command that runs every service you have set up."""
import os
import socket
import subprocess
import sys
import threading
import time

from . import config, discord_api
from .cronlib import HOME

LOGDIR = HOME / "logs"
PY = sys.executable


def services():
    """name -> (command, is_configured). Only configured ones are started."""
    cfg = config.load()
    return {
        "cron": ([PY, "-m", "ava.cron_cmd", "run"], True),
        "telegram": ([PY, "-m", "ava", "telegram", "run"],
                     bool(cfg.get("telegram", {}).get("token"))),
        "discord": ([PY, "-m", "ava.discord_bot", "run"],
                    bool(discord_api.load().get("token"))),
        "gateway": ([PY, "-m", "ava.gateway", "run"],
                    any(isinstance(v, dict) and v.get("enabled") and v.get("owner_ids")
                        for v in (cfg.get("channels") or {}).values())),
    }


def online():
    """True when the internet is reachable (a quick connection test)."""
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53), ("9.9.9.9", 443)):
        try:
            socket.create_connection((host, port), timeout=3).close()
            return True
        except OSError:
            continue
    return False


class Service(object):
    def __init__(self, name, cmd):
        self.name, self.cmd = name, cmd
        self.proc = None
        self.started = 0.0
        self.delay = 5
        self.next_try = 0.0

    def _pump(self, proc):
        LOGDIR.mkdir(parents=True, exist_ok=True)
        with open(str(LOGDIR / (self.name + ".log")), "a") as log:
            for line in proc.stdout:
                text = line.rstrip()
                print("[%s] %s" % (self.name, text), flush=True)
                log.write(text + "\n")
                log.flush()

    def start(self):
        self.proc = subprocess.Popen(self.cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, universal_newlines=True,
                                     env=dict(os.environ, PYTHONUNBUFFERED="1"))
        self.started = time.time()
        threading.Thread(target=self._pump, args=(self.proc,), daemon=True).start()
        print("== started %s ==" % self.name, flush=True)

    def check(self):
        """Restart after a crash, waiting longer each time it fails quickly."""
        if self.proc is None or self.proc.poll() is None:
            return
        if self.next_try == 0.0:
            ran = time.time() - self.started
            self.delay = 5 if ran > 60 else min(self.delay * 2, 120)
            self.next_try = time.time() + self.delay
            print("!! %s stopped (code %s). Restarting in %ds" % (self.name, self.proc.returncode, self.delay), flush=True)
        elif time.time() >= self.next_try:
            self.next_try = 0.0
            self.start()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def run(table_fn=services, tick=3, rescan=30, max_seconds=None, net_fn=online, net_every=10):
    running = {}
    last_scan = last_net = 0.0
    net = None
    t0 = time.time()
    print("AVA is running. Press Ctrl+C to stop everything.")
    try:
        while max_seconds is None or time.time() - t0 < max_seconds:
            if time.time() - last_scan >= rescan:
                last_scan = time.time()
                for name, (cmd, ok) in table_fn().items():
                    if ok and name not in running:
                        running[name] = Service(name, cmd)
                        running[name].start()
                    elif not ok and name in running:
                        running.pop(name).stop()
                        print("== stopped %s (no longer set up) ==" % name, flush=True)
            if time.time() - last_net >= net_every:
                last_net = time.time()
                now_net = net_fn()
                if net is not None and now_net != net:
                    if now_net:
                        print("== internet is back: restarting anything that stopped ==", flush=True)
                        for s in running.values():
                            if s.proc is not None and s.proc.poll() is not None:
                                s.delay, s.next_try = 5, time.time()
                    else:
                        print("== internet is down: waiting, services keep retrying ==", flush=True)
                net = now_net
            for s in running.values():
                s.check()
            time.sleep(tick)
    except KeyboardInterrupt:
        pass
    for s in running.values():
        s.stop()
    print("\nAll services stopped.")
    return 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["list"]:
        for name, (cmd, ok) in services().items():
            print("%-9s %s" % (name, "will run" if ok else "not set up (skipped)"))
        return 0
    if a:
        print("ava-run        run everything that is set up\nava-run list   show what would run")
        return 1
    return run()



# WHATSAPP_SERVICE: ava-run also starts WhatsApp
_plain_services = services


def services():
    table = _plain_services()
    wa = HOME / "whatsapp"
    table["whatsapp"] = ([PY, "-m", "ava.whatsapp_bot", "run"],
                         bool((config.load().get("whatsapp") or {}).get("owner"))
                         and (wa / "node_modules").exists())
    return table


run.__defaults__ = (services,) + run.__defaults__[1:]


# WA_CLOUD_SERVICE
_before_cloud_services = run.__defaults__[0]


def _cloud_services():
    import shutil
    from . import wa_cloud
    table = _before_cloud_services()
    table["wacloud"] = ([PY, "-m", "ava.wa_cloud"],
                        wa_cloud.ready() and bool(shutil.which("cloudflared")))
    return table


run.__defaults__ = (_cloud_services,) + run.__defaults__[1:]


# COLLECTOR_SERVICE
_before_collector = run.__defaults__[0]


def _collector_services():
    from . import knowledge
    table = _before_collector()
    table["collector"] = ([PY, "-m", "ava.collector"], bool(knowledge.bot()))
    return table


run.__defaults__ = (_collector_services,) + run.__defaults__[1:]


# BOTAGENT_SERVICE
_before_botagents = run.__defaults__[0]


def _botagent_services():
    from . import botagents
    table = _before_botagents()
    table["botagents"] = ([PY, "-m", "ava.botagents"], bool(botagents.bots()))
    return table


run.__defaults__ = (_botagent_services,) + run.__defaults__[1:]


# SPIDER_SERVICE: the always-on crawler, when switched on in setup
_before_spider = run.__defaults__[0]


def _spider_services():
    from .engine import spider
    table = _before_spider()
    table["spider"] = ([PY, "-m", "ava.engine.spider"], spider.FLAG.exists())
    return table


run.__defaults__ = (_spider_services,) + run.__defaults__[1:]

# LOCAL_AT_START
_before_local = run.__defaults__[0]


def _local_services():
    from . import localllm
    table = _before_local()
    table["local"] = ([PY, "-m", "ava.localauto", "start"], localllm.installed())
    return table


run.__defaults__ = (_local_services,) + run.__defaults__[1:]

# WA_PANEL_SERVICE
_before_panel = run.__defaults__[0]


def _panel_services():
    table = _before_panel()
    table["panel"] = ([PY, "-m", "ava.wapanel", "serve"], True)
    return table


run.__defaults__ = (_panel_services,) + run.__defaults__[1:]

# TG_CONNECT_RESTART: restart WhatsApp when a Telegram message asks
_check_before_flag = Service.check


def _flag_check(self):
    flag = HOME / "whatsapp" / "restart_now"
    if self.name == "whatsapp" and flag.exists():
        flag.unlink()
        self.stop()
        self.next_try, self.delay = 0.0, 5
        self.start()
        return
    _check_before_flag(self)


Service.check = _flag_check

# WA_FAST_RESTART: WhatsApp restarts in 2 seconds, not after a long wait
_plain_check = Service.check


def _quick_check(self):
    _plain_check(self)
    if self.name == "whatsapp" and self.next_try and self.delay < 40:
        self.next_try = min(self.next_try, time.time() + 2)


Service.check = _quick_check

# WA_ADMIN_RESTART: reconnect WhatsApp 20 seconds after the numbers change
_check_before_admin = Service.check


def _admin_check(self):
    flag = HOME / "whatsapp" / "restart_later"
    if self.name == "whatsapp" and flag.exists() and time.time() - flag.stat().st_mtime > 20:
        flag.unlink()
        self.stop()
        self.next_try, self.delay = 0.0, 5
        self.start()
        return
    _check_before_admin(self)


Service.check = _admin_check


# NEXORA_SERVICE
_before_nexora = run.__defaults__[0]


def _nexora_services():
    from . import nexora
    table = _before_nexora()
    table["nexora"] = ([PY, "-m", "ava.nexora", "run"], nexora.ready())
    return table


run.__defaults__ = (_nexora_services,) + run.__defaults__[1:]


# NEXORA_SERVER_SERVICE
_before_nexora_server = run.__defaults__[0]


def _nexora_server_services():
    from . import nexoraserver
    table = _before_nexora_server()
    table["nexoraserver"] = ([PY, "-m", "ava.nexoraserver", "run"], nexoraserver.ready())
    return table


run.__defaults__ = (_nexora_server_services,) + run.__defaults__[1:]


# LOCAL_ALWAYS: the local model starts together with AVA
_before_local_always = run.__defaults__[0]


def _local_always_services():
    from . import smallmodels
    table = _before_local_always()
    table["local"] = ([PY, "-m", "ava.smallmodels", "serve"], smallmodels.ready())
    return table


run.__defaults__ = (_local_always_services,) + run.__defaults__[1:]


# UPDATE_WATCH
_before_update_watch = run.__defaults__[0]


def _update_watch_services():
    table = _before_update_watch()
    table["updates"] = ([PY, "-m", "ava.updates", "watch"], True)
    return table


run.__defaults__ = (_update_watch_services,) + run.__defaults__[1:]


# WORK_SERVICES
_before_work = run.__defaults__[0]


def _work_services():
    from . import camwatch
    table = _before_work()
    table["tasks"] = ([PY, "-m", "ava.tasks", "serve"], True)
    table["cameras"] = ([PY, "-m", "ava.camwatch", "serve"],
                        any(c.get("on") for c in camwatch.load().values()))
    return table


run.__defaults__ = (_work_services,) + run.__defaults__[1:]


# ONE_AVA: only one AVA at a time, and keep the phone awake
_plain_main = main


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a:
        return _plain_main(argv)
    from . import keeper
    lock = keeper.locked("runall.lock")
    if not lock:
        print("AVA আগে থেকেই চলছে।")
        return 3
    keeper.wake()
    try:
        return _plain_main(argv)
    finally:
        lock.close()


if __name__ == "__main__":
    sys.exit(main())
