"""ava-doctor: really tests every tool and service and tells the truth (PASS / FAIL / SKIP)."""
import os
import re
import shutil
import sys
import time

from . import config
from .cronlib import HOME

RESULTS = []


def record(name, status, detail=""):
    RESULTS.append((name, status, detail))
    mark = {"PASS": "[PASS]", "FAIL": "[FAIL]", "SKIP": "[skip]"}[status]
    print("%s %-22s %s" % (mark, name, str(detail)[:150].replace("\n", " ")), flush=True)


def guard(name):
    def deco(fn):
        def wrapper(*a, **k):
            try:
                fn(*a, **k)
            except Exception as e:
                record(name, "FAIL", "crashed: %s: %s" % (type(e).__name__, e))
        return wrapper
    return deco


def _tool(name):
    from .tools import REGISTRY
    return REGISTRY.get(name)


def _scrub(text, *secrets):
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text


@guard("tools-loaded")
def t_registry():
    from .tools import REGISTRY
    names = sorted(REGISTRY)
    record("tools-loaded", "PASS" if len(names) >= 5 else "FAIL", ", ".join(names))
    for n, err in REGISTRY.errors.items():
        record("broken-tool " + n, "FAIL", err)


@guard("files")
def t_files():
    t = _tool("files")
    if not t:
        return record("files", "SKIP", "tool file not installed")
    d = HOME / "doctor_tmp"
    d.mkdir(parents=True, exist_ok=True)
    f = str(d / "probe.txt")
    try:
        lvl = t.check({"action": "write", "path": f})[0]
        r = t.run({"action": "write", "path": f, "content": "alpha beta\n"})
        ok1 = open(f).read() == "alpha beta\n"
        t.run({"action": "patch", "path": f, "old": "beta", "new": "gamma"})
        ok2 = open(f).read() == "alpha gamma\n"
        cid = re.search(r"id=(\d+)", t.run({"action": "patch", "path": f, "old": "gamma", "new": "delta"})).group(1)
        t.run({"action": "restore", "id": cid})
        ok3 = open(f).read() == "alpha gamma\n"
        record("files", "PASS" if (ok1 and ok2 and ok3 and lvl != "deny") else "FAIL",
               "write=%s patch=%s undo=%s" % (ok1, ok2, ok3))
    finally:
        shutil.rmtree(str(d), ignore_errors=True)


@guard("skills")
def t_skills():
    t = _tool("skills")
    if not t:
        return record("skills", "SKIP", "tool file not installed")
    t.run({"action": "save", "name": "doctor-probe", "content": "# probe\n1. step"})
    got = t.run({"action": "read", "name": "doctor-probe"})
    t.run({"action": "delete", "name": "doctor-probe"})
    gone = "ERROR" in t.run({"action": "read", "name": "doctor-probe"})
    record("skills", "PASS" if ("probe" in got and gone) else "FAIL", "save/read/delete real file")


@guard("make-tool")
def t_maketool():
    t = _tool("maketool")
    if not t:
        return record("make-tool", "SKIP", "tool file not installed")
    code = 'NAME = "doctor_probe"\nDESCRIPTION = "probe"\ndef run(args, cwd=None):\n    return "pong:" + str(args.get("x"))\n'
    msg = t.run({"action": "create", "name": "doctor_probe", "code": code})
    tool = _tool("doctor_probe")
    out = tool.run({"x": "7"}) if tool else "tool not found: " + msg
    t.run({"action": "delete", "name": "doctor_probe"})
    record("make-tool", "PASS" if out == "pong:7" else "FAIL", "new tool created, called, deleted -> %s" % out)


@guard("schedule")
def t_schedule():
    t = _tool("schedule")
    if not t:
        return record("schedule", "SKIP", "tool file not installed")
    t.run({"action": "add", "name": "doctor-probe", "when": "every 1h", "kind": "notify", "payload": "probe"})
    listed = "doctor-probe" in t.run({"action": "list"})
    t.run({"action": "remove", "name": "doctor-probe"})
    gone = "doctor-probe" not in t.run({"action": "list"})
    record("schedule", "PASS" if (listed and gone) else "FAIL", "add/list/remove real job")


@guard("web-search")
def t_web():
    t = _tool("web")
    if not t:
        return record("web-search", "SKIP", "tool file not installed")
    r = t.run({"action": "search", "query": "python programming language", "limit": "2"})
    record("web-search", "PASS" if re.search(r"^1\. ", r, re.M) else "FAIL", r.splitlines()[0] if r else "empty")
    page = t.run({"action": "open", "url": "https://example.com"})
    record("web-open-page", "PASS" if "Example Domain" in page else "FAIL", page[:100])


@guard("github")
def t_github():
    cfg = config.load()
    tok = cfg["github"]["token"]
    if not tok:
        return record("github", "SKIP", "not set up (ava github)")
    from .providers import github as gh
    u = gh.whoami(tok)
    record("github", "PASS", "logged in as %s" % u.get("login"))


@guard("telegram")
def t_telegram():
    tok = config.load()["telegram"]["token"]
    if not tok:
        return record("telegram", "SKIP", "not set up (ava telegram setup)")
    from .providers import telegram as tg
    try:
        me = tg.call(tok, "getMe")
        record("telegram", "PASS", "bot @%s reachable" % me.get("username"))
    except tg.TelegramError as e:
        record("telegram", "FAIL", _scrub(str(e), tok))


@guard("discord")
def t_discord():
    from . import discord_api as D
    cfg = D.load()
    if not cfg["token"]:
        return record("discord", "SKIP", "not set up (ava-discord setup)")
    try:
        record("discord", "PASS", "bot %s reachable" % D.me(cfg["token"]).get("username"))
    except D.DiscordError as e:
        record("discord", "FAIL", _scrub(str(e), cfg["token"]))


@guard("providers")
def t_providers():
    from .providers import compat, pool
    plist = [p for p in pool.providers(config.load()) if p.get("enabled", True)]
    if not plist:
        return record("providers", "FAIL", "no usable provider")
    for p in plist:
        if p.get("name") == "local":
            continue
        t0 = time.time()
        try:
            r = compat.chat(p["base_url"], p["api_key"], p["model"],
                            [{"role": "user", "content": "Reply with the single word OK"}], timeout=45)
            record("model " + p["name"], "PASS" if r.strip() else "FAIL",
                   "%s answered in %.1fs: %s" % (p["model"], time.time() - t0, r.strip()[:40]))
        except compat.ApiError as e:
            record("model " + p["name"], "FAIL", _scrub(str(e), p["api_key"]))


@guard("local-model")
def t_local():
    from . import modelcmd
    from . import localmodel as L
    have = L._meta()
    if not have:
        return record("local-model", "SKIP", "no local model installed")
    record("local-model", "PASS", "%d installed; server %s" % (len(have), "running" if modelcmd._healthy() else "stopped (starts on demand)"))


def main(argv=None):
    print("AVA doctor: every line below is a REAL test, nothing is simulated.\n")
    for fn in (t_registry, t_files, t_skills, t_maketool, t_schedule, t_web,
               t_github, t_telegram, t_discord, t_providers, t_local):
        fn()
    p = sum(1 for _, s, _ in RESULTS if s == "PASS")
    f = sum(1 for _, s, _ in RESULTS if s == "FAIL")
    k = sum(1 for _, s, _ in RESULTS if s == "SKIP")
    print("\nResult: %d passed, %d FAILED, %d skipped" % (p, f, k))
    if f:
        print("Send me the [FAIL] lines above and I will fix exactly those.")
    return 1 if f else 0


if __name__ == "__main__":
    sys.exit(main())
