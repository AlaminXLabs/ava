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


def _is_placeholder(code):
    """True for fake tools that only hand their input back."""
    import ast
    if re.search(r"placeholder|dummy tool|not implemented", code, re.I):
        return True
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    for f in tree.body:
        if isinstance(f, ast.FunctionDef) and f.name == "run":
            for n in ast.walk(f):
                if isinstance(n, (ast.If, ast.For, ast.While, ast.Try, ast.With,
                                  ast.BinOp, ast.Import, ast.ImportFrom,
                                  ast.ListComp, ast.GeneratorExp, ast.Subscript)):
                    return False
                if isinstance(n, ast.Call):
                    name = getattr(n.func, "attr", getattr(n.func, "id", ""))
                    if name not in ("get", "str", "strip"):
                        return False
            return any(isinstance(n, ast.Name) and n.id == "args"
                       for n in ast.walk(f))
    return False


_real_run = run


def run(args, cwd=None):
    if _s(args, "action") == "create" and _is_placeholder(str(args.get("code", ""))):
        return ("ERROR: this is a placeholder tool that does no real work. "
                "Write the real logic, or use an existing tool.")
    return _real_run(args, cwd)


# HYPHEN_FIX: tool names use _ instead of -
def _fix_name(args):
    old = _s(args, "name")
    new = old.lower().replace("-", "_").replace(" ", "_")
    if new == old:
        return args
    code = str(args.get("code", ""))
    for quote in ("'", '"'):
        code = code.replace(quote + old + quote, quote + new + quote)
    return dict(args, name=new, code=code)


_named_run = run


def run(args, cwd=None):
    return _named_run(_fix_name(args), cwd)


# TESTED_TOOLS
import sys as _sys
from .. import truth as _truth
_truth.attach_maketool(_sys.modules[__name__])
