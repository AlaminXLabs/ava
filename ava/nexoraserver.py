"""Starts your NEXORA app server together with AVA. The server file itself is not changed.

    python -m ava.nexoraserver              start it now and show what happens
    python -m ava.nexoraserver use PATH     pick which server.py to use
    python -m ava.nexoraserver off          stop starting it with AVA
"""
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

from . import config

SETTINGS = config.HOME / "nexora" / "server.json"
LOG = config.HOME / "logs" / "nexoraserver.log"
PLACES = ("nexora-app", "nexora")


def settings():
    try:
        return json.loads(SETTINGS.read_text())
    except (OSError, ValueError):
        return {}


def remember(**changes):
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(dict(settings(), **changes)))


def last_used(script):
    """When the server folder last changed: the copy holding your accounts is the newest."""
    times = [script.stat().st_mtime]
    for root, folders, names in os.walk(str(script.parent)):
        folders[:] = [f for f in folders if f not in ("__pycache__", ".git", "node_modules")]
        for name in names:
            if not name.endswith((".pyc", ".log")):
                try:
                    times.append(os.path.getmtime(os.path.join(root, name)))
                except OSError:
                    pass
    return max(times)


def found():
    rows = [Path.home() / d / "server.py" for d in PLACES]
    return sorted((p for p in rows if p.is_file()), key=last_used, reverse=True)


def script():
    chosen = settings().get("script")
    if chosen and Path(chosen).is_file():
        return Path(chosen)
    rows = found()
    return rows[0] if rows else None


def port():
    try:
        address = json.loads((config.HOME / "nexora" / "config.json").read_text())["server"]
        u = urllib.parse.urlparse(address)
        if u.hostname in ("127.0.0.1", "localhost") and u.port:
            return u.port
    except (OSError, ValueError, KeyError):
        pass
    return int(settings().get("port") or 8080)


def answering(number=None):
    try:
        socket.create_connection(("127.0.0.1", number or port()), timeout=2).close()
        return True
    except OSError:
        return False


def ready():
    return not settings().get("off") and script() is not None


def launch(path):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(str(LOG), "ab") as log:
        log.write(("\n=== start %s %s\n" % (path, time.ctime())).encode())
        log.flush()
        return subprocess.Popen([sys.executable, path.name], cwd=str(path.parent),
                                stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                start_new_session=True)


def tail():
    try:
        return "\n".join(LOG.read_text(errors="replace").splitlines()[-15:])
    except OSError:
        return "(no log)"


def ensure(address="http://127.0.0.1:8080", wait=20, out=print):
    """Start the server for a local address when nothing answers there. -> True when it answers."""
    u = urllib.parse.urlparse(address)
    if u.hostname not in ("127.0.0.1", "localhost"):
        return True
    number = u.port or 8080
    remember(port=number)
    if answering(number):
        return True
    path = script()
    if not path:
        out("server.py পাওয়া যায়নি। python -m ava.nexoraserver use /পথ/server.py")
        return False
    out("অ্যাপের সার্ভার চালু করছি: %s" % path)
    proc = launch(path)
    end = time.time() + wait
    while time.time() < end and proc.poll() is None:
        if answering(number):
            out("সার্ভার চলছে (port %d)।" % number)
            return True
        time.sleep(0.5)
    out("সার্ভার port %d-এ চালু হয়নি। শেষ লেখাগুলো:\n%s" % (number, tail()))
    return False


def serve():
    """Kept running by ava-run: start the server whenever nothing answers on its port."""
    child = [None]

    def end(*_):
        if child[0] and child[0].poll() is None:
            child[0].terminate()
        sys.exit(0)

    signal.signal(signal.SIGTERM, end)
    signal.signal(signal.SIGINT, end)
    pause = 5
    while True:
        proc = child[0]
        if (proc is None or proc.poll() is not None) and not answering() and ready():
            if proc is not None:
                print("server stopped; see %s" % LOG, flush=True)
                time.sleep(pause)
                pause = min(pause * 2, 300)
            print("starting %s on port %d" % (script(), port()), flush=True)
            child[0] = launch(script())
        time.sleep(10)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a == ["run"]:
        serve()
    if a[:1] == ["use"] and len(a) == 2:
        path = Path(a[1]).expanduser().resolve()
        if not path.is_file() or path.suffix != ".py":
            print("এই ফাইল নেই:", path)
            return 1
        remember(script=str(path), off=False)
        print("OK:", path)
        return 0
    if a == ["off"]:
        remember(off=True)
        print("OK. Restart ava-run.")
        return 0
    if a:
        print(__doc__)
        return 1
    remember(off=False)
    for path in found():
        print("পাওয়া গেছে: %s  (শেষ ব্যবহার %s)" % (path, time.ctime(last_used(path))))
    print("ব্যবহার হবে:", script() or "কিছু না")
    good = ensure("http://127.0.0.1:%d" % port())
    if good:
        print("সার্ভার সাড়া দিচ্ছে।")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
