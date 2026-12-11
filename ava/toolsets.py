"""Toolsets, Hermes-style: every tool belongs to a toolset (terminal, file, web, skills ...).
You can switch whole toolsets on or off, and a tool that lacks what it needs (an environment
variable, a failed availability check) is hidden from the model instead of failing later."""
import os
import subprocess
import shutil
import sys
import tempfile

from . import config

BUILTIN = {
    "shell": "terminal", "files": "file", "web": "web", "github": "github",
    "telegram": "messaging", "discord": "messaging", "schedule": "cronjob",
    "skills": "skills", "maketool": "skills", "selftest": "debugging",
}


def _real(mod):
    return getattr(mod, "_m", mod)  # user-made tools are wrapped


def toolset_of(name, mod=None):
    ts = getattr(_real(mod), "TOOLSET", None) if mod is not None else None
    return str(ts) if ts else BUILTIN.get(name, "custom")


def disabled():
    try:
        v = (config.load().get("toolsets") or {}).get("disabled") or []
    except Exception:
        return set()
    return set(str(x) for x in v)


def usable(name, mod):
    """(True, '') when the model may see and call this tool, else (False, reason)."""
    ts = toolset_of(name, mod)
    if ts in disabled():
        return False, "toolset '%s' is turned off (turn on: ava-tools enable %s)" % (ts, ts)
    real = _real(mod)
    missing = [e for e in (getattr(real, "REQUIRES_ENV", None) or []) if not os.environ.get(e)]
    if missing:
        return False, "needs environment variable(s): " + ", ".join(missing)
    fn = getattr(real, "available", None)
    if callable(fn):
        try:
            if not fn():
                return False, "its availability check says it cannot work here"
        except Exception as e:
            return False, "availability check crashed: %s" % e
    return True, ""


def _all():
    from .tools import REGISTRY
    REGISTRY.refresh()
    return sorted(REGISTRY.items(), key=lambda kv: (toolset_of(kv[0], kv[1]), kv[0]))


def _set_disabled(names):
    cfg = config.load()
    cfg["toolsets"] = {"disabled": sorted(names)}
    config.save(cfg)


# ------------------------------------------------------------------ commands

def cmd_list():
    off = disabled()
    print("%-11s %-14s %s" % ("TOOLSET", "TOOL", "STATUS"))
    for n, m in _all():
        ok, why = usable(n, m)
        print("%-11s %-14s %s" % (toolset_of(n, m), n, "on" if ok else "OFF/hidden: " + why))
    sets = sorted(set(toolset_of(n, m) for n, m in _all()))
    print("\nToolsets: " + ", ".join(s + (" (off)" if s in off else "") for s in sets))
    return 0


def _known_sets():
    return set(toolset_of(n, m) for n, m in _all())


def cmd_switch(name, on):
    if name not in _known_sets():
        print("ERROR: no such toolset. Known: " + ", ".join(sorted(_known_sets())))
        return 1
    cur = disabled()
    cur.discard(name) if on else cur.add(name)
    _set_disabled(cur)
    print("toolset %s is now %s" % (name, "ON" if on else "OFF"))
    return 0


def cmd_info(name):
    for n, m in _all():
        if n == name:
            ok, why = usable(n, m)
            print("tool     :", n)
            print("toolset  :", toolset_of(n, m))
            print("status   :", "on" if ok else "hidden - " + why)
            print("about    :", m.DESCRIPTION[:400])
            return 0
    print("ERROR: no such tool")
    return 1


# ------------------------------------------------------------------ self test

def _selftest():
    from .core.agent import Agent, build_system_prompt
    from . import tools
    from .tools import maketool

    results = []

    def check(name, ok, detail=""):
        results.append(bool(ok))
        print("%-6s %-38s %s" % ("[PASS]" if ok else "[FAIL]", name, str(detail)[:100]))

    def desc():
        return build_system_prompt("en")

    check("shell is in the 'terminal' toolset", toolset_of("shell", tools.REGISTRY.get("shell")) == "terminal")
    check("tool visible by default", "- shell:" in desc())

    # turning a toolset off hides it AND blocks calls
    check("disable toolset", cmd_switch("terminal", False) == 0)
    check("hidden from the model's prompt", "- shell:" not in desc())
    seen = []
    replies = iter(['<tool>{"name":"shell","args":{"command":"echo hi"}}</tool>', "Could not run it."])
    a = Agent("k", "m", approver=lambda *x: True, on_event=seen.append,
              chat_fn=lambda m: next(replies), sleep=lambda s: None)
    a.say("run echo hi")
    text = "\n".join(seen)
    check("a call to a disabled tool is refused", "not available" in text and "exit=0" not in text, text[-90:])
    check("enable toolset again", cmd_switch("terminal", True) == 0 and "- shell:" in desc())
    check("unknown toolset rejected", cmd_switch("nonsense", False) == 1)

    # user-made tool: custom toolset, own toolset, needs an env var, availability check
    code = ('NAME = "probe_tool"\nDESCRIPTION = "probe"\nTOOLSET = "lab"\n'
            'REQUIRES_ENV = ["AVA_PROBE_KEY"]\ndef run(args, cwd=None):\n    return "probe-ok"\n')
    out = maketool.run({"action": "create", "name": "probe_tool", "code": code})
    check("user tool created", "ready to use" in out, out)
    m = tools.REGISTRY.get("probe_tool")
    check("own toolset name used", toolset_of("probe_tool", m) == "lab")
    check("hidden while env var missing", "- probe_tool:" not in desc() and not usable("probe_tool", m)[0],
          usable("probe_tool", m)[1])
    os.environ["AVA_PROBE_KEY"] = "x"
    check("shown when env var is set", "- probe_tool:" in desc())
    code2 = code.replace('REQUIRES_ENV = ["AVA_PROBE_KEY"]\n', 'def available():\n    return False\n')
    maketool.run({"action": "create", "name": "probe_tool", "code": code2})
    check("failed availability check hides tool", "- probe_tool:" not in desc())
    code3 = code2.replace("return False", "raise RuntimeError('boom')")
    maketool.run({"action": "create", "name": "probe_tool", "code": code3})
    check("crashing check hides tool, no crash", "- probe_tool:" not in desc())
    maketool.run({"action": "create", "name": "plain_tool",
                  "code": 'NAME = "plain_tool"\nDESCRIPTION = "p"\ndef run(args, cwd=None):\n    return "x"\n'})
    check("tool without TOOLSET goes to 'custom'",
          toolset_of("plain_tool", tools.REGISTRY.get("plain_tool")) == "custom")
    cmd_switch("custom", False)
    check("custom toolset can be switched off", "- plain_tool:" not in desc())
    cmd_switch("custom", True)
    maketool.run({"action": "delete", "name": "probe_tool"})
    maketool.run({"action": "delete", "name": "plain_tool"})
    cmd_list()

    p = sum(results)
    print("\nResult: %d passed, %d FAILED" % (p, len(results) - p))
    return 0 if p == len(results) else 1


def cmd_test():
    print("Toolsets test: real tool loading and a real agent loop in a throw-away folder.")
    print("Only the AI model's replies are scripted.\n")
    tmp = tempfile.mkdtemp(prefix="ava-toolsets-test-")
    try:
        return subprocess.run([sys.executable, "-m", "ava.toolsets", "--selftest"],
                              env=dict(os.environ, AVA_HOME=tmp)).returncode
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


USAGE = (
    "ava-tools list               every tool, its toolset, and whether the model can use it\n"
    "ava-tools enable <toolset>   turn a toolset on\n"
    "ava-tools disable <toolset>  turn a toolset off (hidden from the model, calls refused)\n"
    "ava-tools info <tool>        details of one tool\n"
    "ava-tools test               full end-to-end test"
)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["--selftest"]:
        return _selftest()
    if not a or a[0] == "list":
        return cmd_list()
    if a[0] == "test":
        return cmd_test()
    if a[0] in ("enable", "disable") and len(a) == 2:
        return cmd_switch(a[1], a[0] == "enable")
    if a[0] == "info" and len(a) == 2:
        return cmd_info(a[1])
    print(USAGE)
    return 1


if __name__ == "__main__":
    sys.exit(main())
