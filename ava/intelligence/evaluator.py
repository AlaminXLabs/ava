"""Checks which models work, how fast, and how well they do small tasks."""
import ast
import json
import re
import time
import urllib.request

from .. import config
from ..providers import compat, pool
from . import router

QUESTIONS = {
    "reasoning": "What is 17 * 23 + 9? Reply with the number only.",
    "chat": "বাংলাদেশের রাজধানীর নাম বাংলায় এক শব্দে লেখো।",
    "code": "Write a Python function add(a, b) that returns their sum. Reply with code only.",
}
CODE_MODEL = re.compile(r"coder|codestral|devstral|code", re.I)


def passed(task, reply):
    if task == "reasoning":
        return "400" in reply
    if task == "chat":
        return "ঢাকা" in reply
    block = re.search(r"```(?:python)?\n(.*?)```", reply, re.S)
    try:
        tree = ast.parse(block.group(1) if block else reply.strip())  # read, never run
    except (SyntaxError, ValueError):
        return False
    return any(isinstance(n, ast.FunctionDef) and n.name == "add"
               and any(isinstance(x, ast.Return) for x in ast.walk(n)) for n in tree.body)


def ask(p, text, call=None):
    start = time.time()
    reply = (call or pool._call)(p, [{"role": "user", "content": text}])
    if not str(reply).strip():
        raise compat.ApiError("empty reply")
    return str(reply), round(time.time() - start, 2)


def model_list(p):
    """Model names the provider offers, [] when it does not say."""
    if not str(p.get("base_url", "")).startswith("https://"):
        return []
    req = urllib.request.Request(p["base_url"].rstrip("/") + "/models",
                                 headers={"Authorization": "Bearer " + p["api_key"]})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            rows = json.loads(r.read(20000000)).get("data", [])
        return [str(m["id"]) for m in rows if isinstance(m, dict) and m.get("id")]
    except (OSError, ValueError, KeyError, AttributeError):
        return []


def free_backups(p, data, out=print, call=None, listing=model_list):
    """For OpenRouter only: find working ':free' models to use when credit runs out."""
    names = [n for n in listing(p) if n.endswith(":free")]
    code = [n for n in names if CODE_MODEL.search(n)]
    for task, pool_names in (("chat", [n for n in names if n not in code]), ("code", code)):
        for name in pool_names[:4]:
            entry = "%s#%s" % (p["name"], task)
            try:
                reply, seconds = ask(dict(p, model=name), QUESTIONS[task], call)
            except (compat.ApiError, OSError, RuntimeError):
                continue
            if not passed(task, reply):
                continue
            data["providers"].setdefault(p["name"], {}).setdefault("models", {})[task] = name
            data["providers"][entry] = {"ok": True, "latency": seconds, "tier": "free",
                                        "checked": time.time()}
            out("    free backup for %s: %s" % (task, name))
            break


def scan(out=print, call=None, listing=model_list):
    data = router.load()
    rows = pool.providers(config.load())
    if not rows:
        out("No providers. Run: ava provider add")
        return data
    for p in rows:
        info = data["providers"].setdefault(p["name"], {})
        try:
            _, info["latency"] = ask(p, "Reply with the word ok", call)
            info["ok"], info["error"] = True, ""
        except (compat.ApiError, OSError, RuntimeError) as e:
            info["ok"] = False
            info["error"] = str(e).replace(p["api_key"], "***")[:150]
        info["checked"] = time.time()
        out("%-20s %-5s %s %s" % (p["name"], router.tier_of(p, info),
                                  "works %.1fs" % info["latency"] if info["ok"] else "FAILED",
                                  info["error"]))
        if p.get("type") == "openrouter":
            free_backups(p, data, out, call, listing)
    router.save(data)
    return data


def test(out=print, call=None):
    data = router.load()
    for p in router.expand(pool.providers(config.load()), data):
        info = data["providers"].setdefault(p["name"], {})
        marks = []
        for task, question in sorted(QUESTIONS.items()):
            try:
                reply, info["latency"] = ask(p, question, call)
                good = passed(task, reply)
            except (compat.ApiError, OSError, RuntimeError):
                good = False
            info.setdefault("score", {})[task] = 2 if good else -1
            marks.append("%s=%s" % (task, "ok" if good else "no"))
        out("%-24s %s" % (p["name"], "  ".join(marks)))
    router.save(data)
    return data
