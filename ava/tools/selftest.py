"""Auto testing: checks AVA's tools and saved skills, and test-runs a tool."""
import json
import subprocess
import re
import threading
import time

from ..cronlib import HOME
from . import skills

NAME = "selftest"
DESCRIPTION = (
    'Test tools and skills. args: {"action": "all"|"tool"|"report", "name": "<tool>", '
    '"args": {<test input>}, "expect": "<text the output must contain>"}. '
    'After creating a tool with maketool, ALWAYS test it with action tool; if it fails, '
    'fix it and test again. After saving a skill, run action all.'
)
REPORT = HOME / "selftest.json"
BLOCK = re.compile(r"```(?:sh|bash|shell)\n(.*?)```", re.S)


def _target(args):
    name = str(args.get("name", "")).strip()
    targs = args.get("args") or {}
    if isinstance(targs, str):
        try:
            targs = json.loads(targs)
        except ValueError:
            targs = {}
    return name, targs if isinstance(targs, dict) else {}


def check(args):
    action = str(args.get("action", "")).strip()
    if action in ("all", "report"):
        return "safe", "read-only checks"
    if action != "tool":
        return "deny", "unknown selftest action"
    from . import REGISTRY
    name, targs = _target(args)
    mod = REGISTRY.get(name)
    if mod is None or name == NAME:
        return "safe", "nothing will be run"
    level, reason = mod.check(targs)
    if level in ("deny", "danger"):
        return level, reason
    return "ask", "test-runs the tool " + name


def summarize(args):
    name, targs = _target(args)
    return "%s %s %s" % (args.get("action", ""), name, json.dumps(targs)[:200] if name else "")


def _check_tools():
    from . import REGISTRY
    REGISTRY.refresh()
    ok, bad = 0, []
    for name, mod in list(REGISTRY.items()):
        missing = [f for f in ("check", "summarize", "run") if not callable(getattr(mod, f, None))]
        if not getattr(mod, "DESCRIPTION", ""):
            missing.append("DESCRIPTION")
        if missing:
            bad.append("tool %s: missing %s" % (name, ", ".join(missing)))
        else:
            ok += 1
    bad += ["tool %s: did not load: %s" % (k, v) for k, v in REGISTRY.errors.items()]
    return ok, bad


def _check_skills():
    ok, bad = 0, []
    for name in skills.names():
        try:
            text = (skills.DIR / (name + ".md")).read_text()
            problem = ""
            if not text.strip():
                problem = "empty"
            elif len(text) > 6001:
                problem = "too long"
            elif skills.SECRET.search(text):
                problem = "contains a key"
            for code in BLOCK.findall(text):
                p = subprocess.run(["sh", "-n"], input=code, capture_output=True,
                                   text=True, timeout=10)
                if p.returncode:
                    problem = "shell syntax error: " + p.stderr.strip()[:150]
        except (OSError, UnicodeError, subprocess.TimeoutExpired) as e:
            problem = str(e)[:150]
        if problem:
            bad.append("skill %s: %s" % (name, problem))
        else:
            ok += 1
    return ok, bad


def _test_tool(args, cwd):
    from . import REGISTRY
    name, targs = _target(args)
    mod = REGISTRY.get(name)
    if mod is None or name == NAME:
        return "ERROR: cannot test '%s' %s" % (name, REGISTRY.errors.get(name, ""))
    box = []

    def work():
        try:
            box.append(str(mod.run(targs, cwd=cwd)))
        except BaseException as e:
            box.append("ERROR: crashed: %s: %s" % (type(e).__name__, e))

    start = time.time()
    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(60)
    if not box:
        return "ERROR: TEST FAILED: %s did not finish in 60s" % name
    out = box[0]
    expect = str(args.get("expect", ""))
    if out.startswith("ERROR") or (expect and expect not in out):
        return "ERROR: TEST FAILED: %s\noutput: %s" % (name, out[:1500])
    return "TEST PASSED: %s (%.1fs)\noutput: %s" % (name, time.time() - start, out[:1500])


def run(args, cwd=None):
    action = str(args.get("action", "")).strip()
    if action == "tool":
        return _test_tool(args, cwd)
    if action == "report":
        return REPORT.read_text() if REPORT.is_file() else "(no report yet)"
    if action != "all":
        return "ERROR: unknown action"
    tools_ok, tools_bad = _check_tools()
    skills_ok, skills_bad = _check_skills()
    bad = tools_bad + skills_bad
    text = "tools OK: %d, skills OK: %d, problems: %d" % (tools_ok, skills_ok, len(bad))
    if bad:
        text += "\n" + "\n".join("- " + b for b in bad)
    HOME.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(time.strftime("%Y-%m-%d %H:%M\n") + text + "\n")
    return text
