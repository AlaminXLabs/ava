"""Custom tool toolkit (Phase 3): validate, version, roll back, document, log.

Works on top of the existing user-tool system (ava/tools/maketool.py and the
registry in ava/tools/__init__.py); it replaces nothing. It never executes
tool code: validation reads the source with `ast`. History lives in
~/.ava/user_tools/.history/<name>/ (a hidden sub-folder the loader ignores).
Python 3.8 compatible, standard library only.
"""
import ast
import difflib
import json
import re
import time

from . import codescan

SLUG = re.compile(r"^[a-z][a-z0-9_]{1,30}$")
MAX_CODE = 20000
KEEP_VERSIONS = 20
LOG_LIMIT = 1024 * 1024


def _home():
    from ..cronlib import HOME
    return HOME


def _dir():
    return _home() / "user_tools"


def _hist(name):
    return _dir() / ".history" / name


def _consts(tree):
    """Module-level NAME = ... style assignments as {key: ast node}."""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = node.value
    return out


def _literal(node):
    try:
        return ast.literal_eval(node)
    except (ValueError, SyntaxError, TypeError):
        return None


def validate(source):
    """Check a tool's source without running it.

    Returns dict(verdict, problems, warnings, name, description, scan)."""
    problems, warnings = [], []
    info = {"name": "", "description": ""}
    if not source.strip() or len(source) > MAX_CODE:
        problems.append("code must be 1-%d characters" % MAX_CODE)
        return _result(problems, warnings, info, "ok")
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        problems.append("syntax error line %s: %s" % (e.lineno, e.msg))
        return _result(problems, warnings, info, "block")
    consts = _consts(tree)
    name = _literal(consts["NAME"]) if "NAME" in consts else None
    if not isinstance(name, str) or not SLUG.match(name):
        problems.append("NAME must be a lowercase word (letters, digits, _)")
    else:
        info["name"] = name
    if "DESCRIPTION" not in consts:
        problems.append("DESCRIPTION is missing")
    else:
        desc = _literal(consts["DESCRIPTION"])
        if isinstance(desc, str):
            info["description"] = desc
            if "args" not in desc.lower():
                warnings.append("DESCRIPTION should document the args as JSON")
        else:
            warnings.append("DESCRIPTION is not a plain string literal")
    funcs = dict((n.name, n) for n in tree.body if isinstance(n, ast.FunctionDef))
    run = funcs.get("run")
    if run is None:
        problems.append("def run(args, cwd=None) is missing")
    elif not run.args.args:
        problems.append("run() must accept the args dictionary")
    if "check" not in funcs:
        warnings.append("no check(): every call will ask for approval")
    verdict, found = codescan.scan(source)
    if verdict == "block":
        problems.append("safety scan: " + ", ".join(
            "line %s %s" % (f.line, f.rule) for f in found[:3]))
    elif verdict == "review":
        warnings.append("safety scan: " + ", ".join(f.rule for f in found[:3]))
    return _result(problems, warnings, info, verdict)


def _result(problems, warnings, info, scan_verdict):
    verdict = "block" if problems else ("review" if warnings else "ok")
    return {"verdict": verdict, "problems": problems, "warnings": warnings,
            "name": info["name"], "description": info["description"],
            "scan": scan_verdict}


def arg_names(description):
    """Argument names written like args: {"a": ..., "b": ...} (best effort)."""
    m = re.search(r"args\s*:\s*\{(.*?)\}", description or "", re.S)
    return re.findall(r'"(\w+)"\s*:', m.group(1)) if m else []


def unknown_args(description, args):
    """Keys in args that the description does not document."""
    known = set(arg_names(description))
    return [] if not known else sorted(k for k in args if k not in known)


def duplicates(name, description, exclude=None):
    """Existing tools that clash with this one: [(other_name, reason)]."""
    from .. import tools
    out = []
    mine = (description or "").lower()[:300]
    for other in sorted(tools.REGISTRY):
        if other == exclude:
            continue
        if other == name:
            out.append((other, "same name"))
            continue
        theirs = str(tools.REGISTRY[other].DESCRIPTION).lower()[:300]
        if mine and difflib.SequenceMatcher(None, mine, theirs).ratio() >= 0.75:
            out.append((other, "very similar description"))
    return out


def versions(name):
    """Saved older versions, oldest first: [{id, path, time, size}]."""
    h = _hist(name)
    rows = []
    if h.is_dir():
        for p in sorted(h.glob("*.py")):
            try:
                rows.append({"id": int(p.name.split("-")[0]), "path": p,
                             "time": p.stat().st_mtime, "size": p.stat().st_size})
            except ValueError:
                continue
    return rows


def snapshot(name):
    """Save the current file as a version (skips if identical to the last)."""
    cur = _dir() / (name + ".py")
    if not SLUG.match(name) or not cur.is_file():
        return None
    text = cur.read_text()
    rows = versions(name)
    if rows and rows[-1]["path"].read_text() == text:
        return rows[-1]["path"]
    h = _hist(name)
    h.mkdir(parents=True, exist_ok=True)
    nxt = (rows[-1]["id"] + 1) if rows else 1
    dest = h / ("%04d-%s.py" % (nxt, time.strftime("%Y%m%d-%H%M%S")))
    dest.write_text(text)
    for old in versions(name)[:-KEEP_VERSIONS]:
        old["path"].unlink()
    return dest


def rollback(name, version=None):
    """Restore an older version (default: the newest one that differs).

    The current file is saved first, so a rollback can be undone.
    Returns (ok, message)."""
    if not SLUG.match(name):
        return False, "bad tool name"
    cur = _dir() / (name + ".py")
    rows = versions(name)
    now = cur.read_text() if cur.is_file() else None
    pick = None
    for row in reversed(rows):
        if version is not None and row["id"] != int(version):
            continue
        if version is None and now is not None and row["path"].read_text() == now:
            continue
        pick = row
        break
    if pick is None:
        return False, "no earlier version to restore"
    text = pick["path"].read_text()
    res = validate(text)
    if res["verdict"] == "block":
        return False, "that version is blocked: " + "; ".join(res["problems"][:2])
    if now is not None:
        snapshot(name)
    cur.parent.mkdir(parents=True, exist_ok=True)
    cur.write_text(text)
    return True, "restored %s to version %d" % (name, pick["id"])


def render_doc(source):
    """Markdown documentation for one tool's source."""
    res = validate(source)
    tree = ast.parse(source) if res["name"] else None
    consts = _consts(tree) if tree else {}
    toolset = _literal(consts["TOOLSET"]) if "TOOLSET" in consts else None
    env = _literal(consts["REQUIRES_ENV"]) if "REQUIRES_ENV" in consts else None
    lines = ["# " + (res["name"] or "(unnamed tool)"), "",
             res["description"] or "(no description)", ""]
    args = arg_names(res["description"])
    lines.append("- Arguments: " + (", ".join(args) if args else "not documented"))
    lines.append("- Toolset: %s" % (toolset or "custom"))
    if env:
        lines.append("- Needs environment variables: %s" % ", ".join(env))
    lines.append("- Safety scan: %s" % res["scan"])
    lines.append("- Validation: %s" % res["verdict"])
    for p in res["problems"]:
        lines.append("  - problem: " + p)
    for w in res["warnings"]:
        lines.append("  - note: " + w)
    return "\n".join(lines) + "\n"


def doc_of(name):
    cur = _dir() / (name + ".py")
    if not cur.is_file():
        return None
    return render_doc(cur.read_text())


def _log_file():
    return _home() / "logs" / "tools.jsonl"


def log_run(name, args, result, seconds):
    """Append one line to logs/tools.jsonl (secrets masked, text shortened)."""
    from . import settings
    f = _log_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    if f.is_file() and f.stat().st_size > LOG_LIMIT:
        f.replace(f.with_suffix(".jsonl.1"))
    row = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "tool": name,
           "args": json.dumps(settings.mask(args))[:300],
           "ok": not str(result).startswith(("ERROR", "DENIED")),
           "result": str(result)[:200], "sec": round(float(seconds), 3)}
    with open(str(f), "a") as fh:
        fh.write(json.dumps(row) + "\n")


def recent_runs(count=20):
    f = _log_file()
    if not f.is_file():
        return []
    rows = []
    for line in f.read_text().splitlines()[-count:]:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows
