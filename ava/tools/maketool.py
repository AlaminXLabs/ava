import re

from ..cronlib import HOME

NAME = "maketool"
DESCRIPTION = (
    'Create your own new tools when no existing tool can do the job. '
    'args: {"action": "create"|"list"|"delete", "name": "<lowercase_name>", "code": "<python>"}. '
    'The code is a Python module that defines: NAME = "<same name>"; '
    'DESCRIPTION = "what it does and its args"; def run(args, cwd=None): ... return a string. '
    'Optional: def check(args): return ("safe"|"ask"|"danger", "reason"). '
    'Optional: TOOLSET = "<group>", REQUIRES_ENV = ["ENV_VAR"], def available(): return True/False '
    '(the tool is hidden from you while an env var is missing or available() is False). '
    'Use only the Python standard library unless a package is already installed. '
    'The user must approve creation. The new tool can be used right away.'
)
DIR = HOME / "user_tools"
RESERVED = {"shell", "github", "skills", "schedule", "maketool"}
SLUG = re.compile(r"^[a-z][a-z0-9_]{1,30}$")


def _s(args, key):
    return str(args.get(key, "")).strip()


def check(args):
    action = _s(args, "action")
    if action == "list":
        return "safe", "lists user-made tools"
    if action == "create":
        return "danger", "creates NEW executable code that AVA can run later"
    if action == "delete":
        return "ask", "deletes a user-made tool"
    return "deny", "unknown maketool action"


def summarize(args):
    if _s(args, "action") == "create":
        return "create tool %s:\n%s" % (_s(args, "name"), str(args.get("code", ""))[:700])
    return "%s %s" % (_s(args, "action"), _s(args, "name"))


def run(args, cwd=None):
    from . import REGISTRY
    action = _s(args, "action")
    name = _s(args, "name").lower()
    if action == "list":
        REGISTRY.refresh()
        rows = sorted(p.stem for p in DIR.glob("*.py")) if DIR.is_dir() else []
        bad = ["%s (broken: %s)" % (k, v) for k, v in REGISTRY.errors.items()]
        return "\n".join(rows + bad) or "(no user-made tools yet)"
    if not SLUG.match(name) or name in RESERVED:
        return "ERROR: name must be lowercase letters/digits/underscore and not a built-in name"
    path = DIR / (name + ".py")
    if action == "create":
        code = str(args.get("code", ""))
        if not code.strip() or len(code) > 20000:
            return "ERROR: code must be 1-20000 characters"
        try:
            compile(code, name + ".py", "exec")
        except SyntaxError as e:
            return "ERROR: syntax error line %s: %s" % (e.lineno, e.msg)
        DIR.mkdir(parents=True, exist_ok=True)
        old = path.read_text() if path.is_file() else None
        if old is not None:
            from ..core import toolkit
            toolkit.snapshot(name)  # keep the previous version for rollback
        path.write_text(code)
        REGISTRY.refresh()
        if name not in REGISTRY:
            err = REGISTRY.errors.get(name, "unknown problem")
            if old is None:
                path.unlink()
            else:
                path.write_text(old)
                REGISTRY.refresh()
            return "ERROR: tool did not load: %s" % err
        return "tool created and ready to use now: %s" % name
    if action == "delete":
        if not path.is_file():
            return "ERROR: no such tool"
        from ..core import toolkit
        toolkit.snapshot(name)  # a deleted tool can be restored
        path.unlink()
        REGISTRY.refresh()
        return "deleted tool: " + name
    return "ERROR: unknown action"
