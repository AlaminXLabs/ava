"""A queue of jobs that run side by side, each by its own helper (assistant agent).

Jobs given while AVA is off wait and start with ava-run.
  python -m ava.tasks add "job" | list | cancel N | serve
"""
import contextlib
import fcntl
import json
import os
import subprocess
import sys
import threading
import time

from .cronlib import HOME

FILE = HOME / "jobqueue.json"
AT_ONCE = 3


@contextlib.contextmanager
def book():
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(str(FILE) + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            data = json.loads(FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {"next": 1, "jobs": []}
        yield data
        data["jobs"] = data["jobs"][-60:]
        temp = str(FILE) + ".tmp"
        with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(temp, str(FILE))


def add(text):
    with book() as data:
        number = data["next"]
        data["next"] = number + 1
        data["jobs"].append({"n": number, "text": str(text).strip()[:2000], "state": "waiting",
                             "tries": 0, "added": time.time()})
    return number


def cancel(number):
    with book() as data:
        for job in data["jobs"]:
            if job["n"] == number and job["state"] == "waiting":
                job["state"] = "cancelled"
                return "কাজ %d বাতিল করা হয়েছে।" % number
    return "কাজ %d অপেক্ষায় নেই (চলছে, শেষ, বা এই নম্বর নেই)।" % number


def listing():
    names = {"waiting": "অপেক্ষায়", "running": "চলছে", "done": "শেষ", "failed": "হয়নি", "cancelled": "বাতিল"}
    with book() as data:
        jobs = data["jobs"][-12:]
        running = sum(1 for j in data["jobs"] if j["state"] == "running")
        waiting = sum(1 for j in data["jobs"] if j["state"] == "waiting")
    head = "এখন %d টা সহকারী এজেন্ট কাজ করছে, %d টা কাজ অপেক্ষায়।" % (running, waiting)
    return "\n".join([head] + ["%d. [%s] %s" % (j["n"], names[j["state"]], j["text"][:70]) for j in jobs])


def recover():
    """Jobs cut off by a stop run once more; twice cut off means give up."""
    with book() as data:
        for job in data["jobs"]:
            if job["state"] == "running":
                job["state"] = "waiting" if job["tries"] < 2 else "failed"


def take():
    with book() as data:
        if sum(1 for j in data["jobs"] if j["state"] == "running") >= AT_ONCE:
            return None
        for job in data["jobs"]:
            if job["state"] == "waiting":
                job["state"], job["tries"] = "running", job["tries"] + 1
                return dict(job)
    return None


def ask(text):
    """One helper agent: a separate AVA process. -> (worked, answer)."""
    top = os.path.expanduser("~/ava")
    try:
        p = subprocess.run([sys.executable, "-m", "ava", "ask", text], cwd=os.path.expanduser("~"),
                           env=dict(os.environ, PYTHONPATH=top, AVA_TASK="1"), stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=1200)
    except subprocess.TimeoutExpired:
        return False, "২০ মিনিটেও শেষ হয়নি।"
    out = "\n".join(x for x in p.stdout.decode("utf-8", "replace").splitlines() if not x.startswith("  "))
    try:
        from . import names
        out = out.replace(names.ASK, "")
    except ImportError:
        pass
    if p.returncode or not out.strip():
        return False, (p.stderr.decode("utf-8", "replace") or out).strip()[-400:]
    return True, out.strip()[-3000:]


def work(job, tell):
    try:
        good, answer = ask(job["text"])
    except Exception as error:
        good, answer = False, str(error)[:300]
    with book() as data:
        for item in data["jobs"]:
            if item["n"] == job["n"]:
                item["state"] = "done" if good else "failed"
    tell("কাজ %d %s: %s\n\n%s" % (job["n"], "শেষ" if good else "হয়নি", job["text"][:80], answer))


def step(tell):
    """Start as many waiting jobs as allowed. -> the threads started."""
    started = []
    while True:
        job = take()
        if not job:
            return started
        thread = threading.Thread(target=work, args=(job, tell))
        thread.start()
        started.append(thread)


def serve():
    from . import reminders
    lock = open(str(HOME / "jobqueue.run.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("another task runner is active")
        return
    recover()
    while True:
        step(reminders.deliver)
        time.sleep(3)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a == ["serve"]:
        serve()
    elif a[:1] == ["add"] and len(a) >= 2:
        print("কাজ %d সারিতে রাখা হলো।" % add(" ".join(a[1:])))
    elif a[:1] == ["cancel"] and len(a) == 2 and a[1].isdigit():
        print(cancel(int(a[1])))
    else:
        print(listing())
    return 0


if __name__ == "__main__":
    sys.exit(main())
