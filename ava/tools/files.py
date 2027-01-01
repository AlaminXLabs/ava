import fnmatch
import json
import os
import re
import shutil
import time
from pathlib import Path

from ..cronlib import HOME

NAME = "files"
DESCRIPTION = (
    'Read, search and edit files safely (use this instead of cat/sed in shell). '
    'args: {"action": "list|read|write|patch|search|checkpoints|restore", "path": "...", ...}. '
    'list {path}; read {path, start, end} (line numbers); write {path, content}; '
    'patch {path, old, new, all} replaces text old with new (old must appear exactly once unless all=true); '
    'search {pattern, path, glob} finds text in files; checkpoints = list backups made before every change; '
    'restore {id} puts an earlier version back (undo). Every write/patch is backed up automatically.'
)
CK = HOME / "checkpoints"
INDEX = CK / "index.json"
SECRET_FILES = {"env", "config.json", "discord.json", "email.json", "whatsapp"}
STARTUP = (".bashrc", ".bash_profile", ".bash_login", ".profile", ".zshrc",
           ".zprofile", ".zshenv", ".termux", ".local", ".config")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".cache"}
MAX_BYTES = 1000000
KEEP = 300


def _s(args, key):
    return str(args.get(key, "")).strip()


def _path(raw, cwd):
    p = os.path.expanduser(raw)
    if not os.path.isabs(p):
        p = os.path.join(cwd or str(Path.home()), p)
    return os.path.realpath(p)


def _protected(p):
    ava = os.path.realpath(str(HOME))
    home = os.path.realpath(str(Path.home()))
    if p == ava or p.startswith(ava + os.sep):
        rel = os.path.relpath(p, ava)
        if rel.split(os.sep)[0] in SECRET_FILES or rel.endswith(".key"):
            return True
    return any(p == home + os.sep + d or p.startswith(home + os.sep + d + os.sep) for d in (".ssh", ".gnupg"))


def _inside(p, root):
    root = os.path.realpath(root)
    return p == root or p.startswith(root + os.sep)


def _sensitive(p):
    """Places where a written file can later run as code or change AVA itself."""
    pkg = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    top = os.path.dirname(pkg)
    roots = [str(HOME), pkg]
    if os.path.isfile(os.path.join(top, "pyproject.toml")):
        roots.append(top)
    roots += [os.path.join(str(Path.home()), n) for n in STARTUP]
    return any(_inside(p, r) for r in roots)


def check(args):
    action = _s(args, "action")
    if action in ("checkpoints",):
        return "safe", "lists backups"
    if action not in ("list", "read", "write", "patch", "search", "restore"):
        return "deny", "unknown files action"
    if action == "restore":
        row = next((r for r in _index() if r["id"] == _s(args, "id")), None)
        if row and _sensitive(os.path.realpath(row["path"])):
            return "danger", "restores AVA or startup file " + row["path"]
        return "ask", "restores a backup"
    p = _path(_s(args, "path") or ".", None)
    if _protected(p):
        return "deny", "this file holds secret keys and is never shown or changed"
    if action in ("list", "read", "search"):
        return "safe", "reads files"
    if _sensitive(p):
        return "danger", "changes AVA itself or a startup file"
    home = os.path.realpath(str(Path.home()))
    if p.startswith(home + os.sep):
        return "safe", "edits a file in your home folder (a backup is kept)"
    return "ask", "edits a file outside your home folder"


def summarize(args):
    return "%s %s" % (_s(args, "action"), _s(args, "path") or _s(args, "id") or _s(args, "pattern"))


def _index():
    try:
        return json.loads(INDEX.read_text())
    except (OSError, ValueError):
        return []


def _checkpoint(p):
    CK.mkdir(parents=True, exist_ok=True)
    rows = _index()
    last = int(rows[-1]["id"]) if rows else 0
    cid = "%d" % max(int(time.time() * 1000), last + 1)
    existed = os.path.isfile(p)
    if existed:
        shutil.copy2(p, str(CK / (cid + ".bak")))
    rows.append({"id": cid, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "path": p, "existed": existed})
    for old in rows[:-KEEP]:
        try:
            os.remove(str(CK / (old["id"] + ".bak")))
        except OSError:
            pass
    INDEX.write_text(json.dumps(rows[-KEEP:], indent=1))
    return cid


def _text(p):
    if os.path.getsize(p) > MAX_BYTES:
        raise ValueError("file is larger than 1 MB")
    data = open(p, "rb").read()
    if b"\0" in data:
        raise ValueError("binary file")
    return data.decode("utf-8", errors="replace")


def run(args, cwd=None):
    action = _s(args, "action")
    try:
        if action == "checkpoints":
            rows = _index()[-30:]
            return "\n".join("%s  %s  %s%s" % (r["id"], r["time"], r["path"], "" if r["existed"] else " (new file)") for r in rows) or "(no backups yet)"
        if action == "restore":
            row = next((r for r in _index() if r["id"] == _s(args, "id")), None)
            if not row:
                return "ERROR: no such backup id"
            _checkpoint(row["path"])
            if row["existed"]:
                shutil.copy2(str(CK / (row["id"] + ".bak")), row["path"])
                return "restored %s" % row["path"]
            if os.path.isfile(row["path"]):
                os.remove(row["path"])
            return "removed %s (it did not exist before)" % row["path"]
        p = _path(_s(args, "path") or ".", cwd)
        if _protected(p):
            return "ERROR: this file holds secret keys and is never shown or changed"
        if action == "list":
            names = sorted(os.listdir(p))[:200]
            return "\n".join(n + ("/" if os.path.isdir(os.path.join(p, n)) else "  %d bytes" % os.path.getsize(os.path.join(p, n))) for n in names) or "(empty)"
        if action == "read":
            lines = _text(p).splitlines()
            a = max(1, int(_s(args, "start") or 1))
            b = min(len(lines), int(_s(args, "end") or a + 299), a + 299)
            out = "\n".join("%d\t%s" % (i, lines[i - 1]) for i in range(a, b + 1))
            return "%s (lines %d-%d of %d)\n%s" % (p, a, b, len(lines), out[:20000])
        if action == "write":
            content = str(args.get("content", ""))
            if len(content) > MAX_BYTES:
                return "ERROR: content larger than 1 MB"
            cid = _checkpoint(p)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(content)
            return "written %s (%d chars). Undo with restore id=%s" % (p, len(content), cid)
        if action == "patch":
            old, new = str(args.get("old", "")), str(args.get("new", ""))
            if not old:
                return "ERROR: old text required"
            text = _text(p)
            n = text.count(old)
            if n == 0:
                return "ERROR: old text not found (read the file again; it must match exactly)"
            if n > 1 and _s(args, "all").lower() not in ("true", "1", "yes"):
                return "ERROR: old text found %d times; add more surrounding text or set all=true" % n
            cid = _checkpoint(p)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text.replace(old, new))
            return "patched %s (%d change(s)). Undo with restore id=%s" % (p, n, cid)
        if action == "search":
            rx = re.compile(_s(args, "pattern"))
            glob = _s(args, "glob") or "*"
            hits = []
            for dirpath, dirs, files in os.walk(p):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                for f in files:
                    fp = os.path.join(dirpath, f)
                    if not fnmatch.fnmatch(f, glob) or _protected(os.path.realpath(fp)):
                        continue
                    try:
                        for i, line in enumerate(_text(fp).splitlines(), 1):
                            if rx.search(line):
                                hits.append("%s:%d: %s" % (fp, i, line.strip()[:160]))
                    except (OSError, ValueError):
                        continue
                    if len(hits) >= 50:
                        return "\n".join(hits) + "\n(first 50 matches)"
            return "\n".join(hits) or "(no matches)"
        return "ERROR: unknown action"
    except (OSError, ValueError, re.error) as e:
        return "ERROR: %s" % e


# SECRET_FILES_PLUS
SECRET_FILES |= {"github_vault.json", "github_vault.tmp", "config.tmp", "google.json", "appchat.json",
                 "appchat.tmp", "collector.json", "mcp.json", "channels", "search_sync.json"}


# NEXORA_PRIVATE: the app login is never read by the files tool
SECRET_FILES.update({"nexora", "smart.json"})


# POWER_SECRETS
SECRET_FILES.update({"accounts.json", "lessons.json"})


# WORK_SECRETS
SECRET_FILES.update({"cameras.json", "jobqueue.json"})
