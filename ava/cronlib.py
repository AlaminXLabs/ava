"""AVA scheduler: job storage, schedule parsing and a simple runner."""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

HOME = Path(os.environ.get("AVA_HOME", str(Path.home() / ".ava")))
FILE = HOME / "cron.json"
DAYS = {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}
FMT = "%Y-%m-%d %H:%M"


def _field(text, lo, hi):
    out = set()
    for part in text.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/", 1)
            step = int(s)
        if part in ("*", ""):
            a, b = lo, hi
        elif "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
        else:
            a = b = int(part)
        if a < lo or b > hi or step < 1:
            raise ValueError("cron field out of range: " + text)
        out.update(range(a, b + 1, step))
    return out


def _cron_fields(expr):
    f = expr.split()
    if len(f) != 5:
        raise ValueError("cron needs 5 fields: min hour day month weekday")
    return (_field(f[0], 0, 59), _field(f[1], 0, 23), _field(f[2], 1, 31),
            _field(f[3], 1, 12), _field(f[4].replace("7", "0"), 0, 6))


def _hhmm(text):
    h, m = text.split(":")
    h, m = int(h), int(m)
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError("bad time, use HH:MM")
    return h, m


def normalize(spec):
    """Return (kind, value). kinds: every(minutes) | once(datetime) | cron(expr)"""
    s = " ".join(spec.strip().lower().split())
    if s.startswith("every "):
        v = s[6:]
        unit = {"m": 1, "h": 60, "d": 1440}.get(v[-1:])
        if not unit or not v[:-1].isdigit() or int(v[:-1]) < 1:
            raise ValueError("use: every 30m | every 2h | every 1d")
        return "every", int(v[:-1]) * unit
    if s.startswith("daily "):
        h, m = _hhmm(s[6:])
        return "cron", "%d %d * * *" % (m, h)
    if s.startswith("weekly "):
        parts = s.split()
        if len(parts) != 3 or parts[1][:3] not in DAYS:
            raise ValueError("use: weekly mon 09:00")
        h, m = _hhmm(parts[2])
        return "cron", "%d %d * * %d" % (m, h, DAYS[parts[1][:3]])
    if s.startswith("once "):
        return "once", datetime.strptime(s[5:], FMT)
    _cron_fields(s)
    return "cron", s


def next_run(spec, after):
    """Next run time after `after` (naive local datetime), or None."""
    kind, val = normalize(spec)
    if kind == "every":
        return after + timedelta(minutes=val)
    if kind == "once":
        return val if val > after else None
    mins, hrs, dom, mon, dow = _cron_fields(val)
    t = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    for _ in range(366 * 24 * 60):
        if (t.minute in mins and t.hour in hrs and t.day in dom
                and t.month in mon and (t.weekday() + 1) % 7 in dow):
            return t
        t += timedelta(minutes=1)
    return None


def _load():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return []


def _save(jobs):
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(jobs, indent=1))
    os.replace(str(tmp), str(FILE))


def list_jobs():
    return _load()


def add_job(name, spec, kind, payload):
    if kind not in ("shell", "ask", "notify"):
        raise ValueError("kind must be shell, ask or notify")
    nxt = next_run(spec, datetime.now())
    if nxt is None:
        raise ValueError("this schedule has no future run time")
    jobs = _load()
    jid = str(int(time.time() * 1000))[-8:]
    jobs.append({"id": jid, "name": name or jid, "spec": spec, "kind": kind,
                 "payload": payload, "enabled": True, "next": nxt.strftime(FMT),
                 "last": "", "result": ""})
    _save(jobs)
    return jid, nxt.strftime(FMT)


def remove_job(ident):
    jobs = _load()
    keep = [j for j in jobs if ident not in (j["id"], j["name"])]
    _save(keep)
    return len(jobs) - len(keep)


def set_enabled(ident, flag):
    jobs = _load()
    n = 0
    for j in jobs:
        if ident in (j["id"], j["name"]):
            j["enabled"] = flag
            n += 1
    _save(jobs)
    return n


def run_shell(payload):
    try:
        p = subprocess.run(["sh", "-c", payload], capture_output=True,
                           text=True, timeout=300)
        return ("exit=%d " % p.returncode + (p.stdout + p.stderr).strip())[:500]
    except subprocess.TimeoutExpired:
        return "ERROR: timed out after 300s"


def _late_text(seconds):
    m = int(seconds // 60)
    if m < 60:
        return "%dm" % m
    h, m = divmod(m, 60)
    if h < 48:
        return "%dh%02dm" % (h, m)
    return "%dd" % (h // 24)


def run_due(handlers=None, now=None):
    """Run every enabled job whose time has come, including jobs missed while AVA was off.
    A missed job runs once when AVA is back, then goes on with its normal schedule."""
    handlers = dict(handlers or {})
    handlers.setdefault("shell", run_shell)
    now = now or datetime.now()
    jobs = _load()
    done = []
    for j in jobs:
        due = datetime.strptime(j["next"], FMT)
        if not j["enabled"] or due > now:
            continue
        late = (now - due).total_seconds()
        payload = j["payload"]
        if late > 120 and j["kind"] == "notify":
            payload = "%s (was due %s)" % (payload, j["next"])
        fn = handlers.get(j["kind"])
        try:
            res = fn(payload) if fn else "no handler for " + j["kind"]
        except Exception as e:
            res = "ERROR: %s" % e
        if late > 120:
            res = "(ran %s late) %s" % (_late_text(late), res)
        j["last"], j["result"] = now.strftime(FMT), str(res)[:500]
        nxt = next_run(j["spec"], now)
        if nxt is None:
            j["enabled"] = False
        else:
            j["next"] = nxt.strftime(FMT)
        done.append((j["name"], j["result"]))
    if done:
        _save(jobs)
    return done


def loop(handlers=None, interval=20, log=print):
    log("AVA scheduler running. Stop with Ctrl+C.")
    while True:
        for name, res in run_due(handlers):
            log("[%s] %s -> %s" % (datetime.now().strftime("%H:%M:%S"), name, res[:120]))
        time.sleep(interval)


def _selftest():
    t = datetime(2026, 12, 7, 10, 0)
    assert next_run("every 30m", t) == datetime(2026, 12, 7, 10, 30)
    assert next_run("daily 05:20", t) == datetime(2026, 12, 8, 5, 20)
    assert next_run("weekly mon 09:00", t) == datetime(2026, 12, 14, 9, 0)
    assert next_run("*/15 * * * *", t) == datetime(2026, 12, 7, 10, 15)
    assert next_run("once 2026-12-07 09:00", t) is None
    assert next_run("once 2026-12-09 08:30", t) == datetime(2026, 12, 9, 8, 30)
    for bad in ("every 0m", "daily 25:00", "weekly xyz 09:00", "1 2 3"):
        try:
            next_run(bad, t)
        except ValueError:
            continue
        raise AssertionError("should fail: " + bad)
    global HOME, FILE
    import tempfile
    HOME = Path(tempfile.mkdtemp())
    FILE = HOME / "cron.json"
    jid, _ = add_job("t1", "every 1m", "shell", "echo hello")
    assert len(list_jobs()) == 1
    jobs = _load()
    jobs[0]["next"] = "2000-01-01 00:00"
    _save(jobs)
    res = run_due()
    assert res and "hello" in res[0][1], res
    assert remove_job("t1") == 1 and not list_jobs()
    add_job("late", "every 30m", "shell", "echo missed")
    add_job("rem", "daily 05:20", "notify", "medicine")
    add_job("one", "once 2099-01-01 08:00", "shell", "echo once")
    jobs = _load()
    jobs[0]["next"] = "2000-01-01 00:00"
    jobs[1]["next"] = "2000-01-01 05:20"
    jobs[2]["next"] = "2000-01-01 08:00"
    jobs[2]["spec"] = "once 2000-01-01 08:00"
    _save(jobs)
    seen = []
    res = run_due({"notify": lambda t: seen.append(t) or "ok"})
    names = [n for n, _ in res]
    assert names == ["late", "rem", "one"], names
    assert "late" in res[0][1] and "missed" in res[0][1], res[0]
    assert "was due 2000-01-01 05:20" in seen[0], seen
    after = {j["name"]: j for j in _load()}
    assert after["late"]["next"] > "2026" and after["late"]["enabled"]
    assert after["rem"]["next"] > "2026" and after["rem"]["enabled"]
    assert not after["one"]["enabled"]
    assert run_due() == []
    print("CRON SELFTEST OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        _selftest()
    else:
        loop()
