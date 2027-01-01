"""Background programs."""
import json
import os
import signal
import subprocess
import time

from ..cronlib import HOME

NAME = "process"
TOOLSET = "terminal"
DESCRIPTION = ('Long-running programs in the background. args: {"action": "start|list|log|stop", '
               '"command": "python app.py", "id": 1}')
FILE = HOME / "processes.json"
LOGS = HOME / "proc"


def _load():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}


def _born(pid):
    """When this pid started, so a reused pid is not mistaken for our program."""
    try:
        with open("/proc/%d/stat" % pid) as f:
            fields = f.read().rsplit(")", 1)[1].split()
        return "" if fields[0] == "Z" else fields[19]
    except (OSError, IndexError):
        return ""


def _alive(item):
    return bool(item.get("born")) and _born(item["pid"]) == item["born"]


def check(args):
    action = str(args.get("action"))
    if action in ("list", "log"):
        return "safe", "only reads"
    if action == "stop":
        return "ask", "stops a program"
    if action == "start":
        from ..core import permissions
        level, reason = permissions.classify_shell(str(args.get("command", "")))
        return ("ask", "starts a background program") if level == "safe" else (level, reason)
    return "deny", "unknown action"


def summarize(args):
    return "%s %s" % (args.get("action"), args.get("command") or args.get("id") or "")


def run(args, cwd=None):
    try:
        action, items = str(args.get("action")), _load()
        if action == "start":
            command = str(args.get("command", "")).strip()
            if not command:
                return "ERROR: missing command"
            number = str(max([int(k) for k in items] or [0]) + 1)
            LOGS.mkdir(parents=True, exist_ok=True)
            with open(str(LOGS / (number + ".log")), "wb") as log:
                proc = subprocess.Popen(["sh", "-c", command], cwd=cwd, stdout=log, stderr=log,
                                        stdin=subprocess.DEVNULL, start_new_session=True)
            items[number] = {"pid": proc.pid, "command": command, "at": time.strftime("%H:%M"),
                             "born": _born(proc.pid)}
            FILE.write_text(json.dumps(items))
            time.sleep(1)
            state = "running" if proc.poll() is None else "ended with code %d" % proc.returncode
            return "id %s %s" % (number, state)
        if action == "list":
            return "\n".join("%s [%s] %s %s" % (
                k, "running" if _alive(v) else "stopped", v["at"], v["command"])
                for k, v in items.items()) or "no background programs"
        item = items.get(str(args.get("id")))
        if not item:
            return "ERROR: no such id"
        if action == "log":
            with open(str(LOGS / ("%d.log" % int(args["id"]))), "rb") as f:
                return f.read()[-3000:].decode("utf-8", "replace") or "(no output yet)"
        if not _alive(item):
            return "already stopped"
        os.killpg(item["pid"], signal.SIGTERM)
        for _ in range(20):
            if not _alive(item):
                break
            time.sleep(0.1)
        return "stopped"
    except (OSError, ValueError, KeyError) as e:
        return "ERROR: %s" % e
