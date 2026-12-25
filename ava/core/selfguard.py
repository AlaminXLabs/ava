"""AVA may build tools and skills, but never change its own source code."""
import os
import re
from pathlib import Path

PKG = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
TOP = os.path.dirname(PKG)
SRC = TOP if os.path.isfile(os.path.join(TOP, "pyproject.toml")) else PKG
WHY = "AVA's own source code is read-only. Use user tools, skills or a project folder."

_names = [SRC, os.path.realpath(SRC)]
_home = os.path.realpath(str(Path.home()))
if SRC.startswith(_home + os.sep):
    _rel = SRC[len(_home) + 1:]
    _names += [p + _rel for p in ("~/", "$HOME/", "${HOME}/", str(Path.home()) + "/")]
MENTION = re.compile("(?:%s)(?![\\w.-])|(?<![\\w./-])ava/ava(?![\\w-])|ava\\.__file__"
                     % "|".join(re.escape(n) for n in set(_names)))
WRITES = re.compile(
    r">|\btee\b|\bsed\b[^;&|]*\s-\w*i|\b(rm|mv|cp|ln|truncate|dd|touch|chmod|patch|rsync|install)\b"
    r"|\bgit\b[^;&|]*\b(apply|checkout|reset|restore|pull|revert|clean|stash|merge|rebase)\b"
    r"|\bpython3?\s+(-\s|-c\b|<<)")
UPDATE = re.compile(r"\bava-update\b|\bava\s+update\b")


def inside(path):
    p = os.path.realpath(path)
    return p == os.path.realpath(SRC) or p.startswith(os.path.realpath(SRC) + os.sep)


def _shell_blocked(command, cwd):
    text = re.sub(r"\d?>\s*/dev/null|\d>&\d", "", command)
    if UPDATE.search(text):
        return True
    here = bool(cwd) and inside(cwd)
    return bool((here or MENTION.search(text)) and WRITES.search(text))


def _file_blocked(mod, args, cwd):
    action = str(args.get("action", "")).strip()
    if action in ("write", "patch"):
        return inside(mod._path(str(args.get("path", "")).strip() or ".", cwd))
    if action == "restore":
        rid = str(args.get("id", "")).strip()
        return any(r["id"] == rid and inside(r["path"]) for r in mod._index())
    return False


def _guard(mod, blocked):
    check, run = mod.check, mod.run

    def new_check(args):
        return ("deny", WHY) if blocked(args, None) else check(args)

    def new_run(args, cwd=None):
        return "DENIED: " + WHY if blocked(args, cwd) else run(args, cwd)
    mod.check, mod.run = new_check, new_run


def _maker(mod):
    check, run = mod.check, mod.run

    def new_check(args):
        if str(args.get("action", "")).strip() == "view":
            return "safe", "reads a user-made tool"
        if MENTION.search(str(args.get("code", ""))):
            return "deny", WHY
        return check(args)

    def new_run(args, cwd=None):
        if str(args.get("action", "")).strip() == "view":
            name = str(args.get("name", "")).strip().lower()
            path = mod.DIR / (name + ".py")
            if not mod.SLUG.match(name) or not path.is_file():
                return "ERROR: no such tool"
            return path.read_text()[:20000]
        if MENTION.search(str(args.get("code", ""))):
            return "DENIED: " + WHY
        return run(args, cwd)
    mod.check, mod.run = new_check, new_run
    mod.DESCRIPTION += (' To UPDATE a tool: {"action": "view", "name": ...} first, then '
                        '"create" again with the full new code (the old version is kept).')


def install(modules):
    for mod in modules:
        if mod.NAME == "files":
            _guard(mod, lambda a, c, m=mod: _file_blocked(m, a, c))
        elif mod.NAME == "shell":
            _guard(mod, lambda a, c: _shell_blocked(str(a.get("command", "")), c))
        elif mod.NAME == "maketool":
            _maker(mod)


# OPEN_SOURCE: AVA may read its code, and edit it only with the owner's approval
LOCKED = {os.path.realpath(os.path.join(PKG, p)) for p in ("core/selfguard.py", "grants.py")}


def _targets(mod, args, cwd):
    """Source files that this files-tool call would change."""
    action = str(args.get("action", "")).strip()
    if action in ("write", "patch"):
        paths = [mod._path(str(args.get("path", "")).strip() or ".", cwd)]
    elif action == "restore":
        rid = str(args.get("id", "")).strip()
        paths = [r["path"] for r in mod._index() if r["id"] == rid]
    else:
        return []
    return [os.path.realpath(p) for p in paths if inside(p)]


def _file_blocked(mod, args, cwd):
    return any(p in LOCKED for p in _targets(mod, args, cwd))


def open_source(modules):
    for mod in modules:
        if mod.NAME == "files":
            _editable(mod)
    mod_names = [m for m in modules if m.NAME == "files"]
    for m in mod_names:
        m.DESCRIPTION += (" AVA's own code is in %s: read it freely. To change it use "
                          "patch with a full path; the owner must approve each change." % SRC)


def _editable(mod):
    run, summarize = mod.run, mod.summarize

    def new_summarize(args):
        if not _targets(mod, args, None):
            return summarize(args)
        change = "\n".join("%s:\n%s" % (k, str(args[k])[:1200])
                           for k in ("old", "new", "content") if args.get(k))
        return "AVA SOURCE %s\n%s" % (summarize(args), change)

    def new_run(args, cwd=None):
        hits = _targets(mod, args, cwd)
        if not hits:
            return run(args, cwd)
        raw = os.path.expanduser(str(args.get("path", "")))
        if str(args.get("action")) != "restore" and not os.path.isabs(raw):
            return "ERROR: use the full path to change AVA's code"
        path = hits[0]
        old = Path(path).read_bytes() if os.path.isfile(path) else None
        result = run(args, cwd)
        if path.endswith(".py") and os.path.isfile(path):
            try:
                compile(Path(path).read_bytes(), path, "exec")
            except (SyntaxError, ValueError) as e:
                if old is None:
                    os.remove(path)
                else:
                    Path(path).write_bytes(old)
                return "ERROR: change undone, it breaks the code: %s" % e
        return result
    mod.summarize, mod.run = new_summarize, new_run
