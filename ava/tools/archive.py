"""ZIP tool: list, extract and create, with limits against unsafe archives."""
import os
import stat
import zipfile

NAME = "archive"
TOOLSET = "files"
DESCRIPTION = ('ZIP files. args: {"action":"list|extract|create", "path":"file.zip", '
               '"to":"folder to extract into", "source":"file or folder to zip"}')

MAX_FILES = 3000
MAX_BYTES = 500 * 1024 * 1024
BLOCKED = (".ssh", ".bashrc", ".profile", ".ava", ".termux", ".git", ".git-credentials", ".netrc", ".env")


def _path(args, key, cwd):
    value = str(args.get(key, "")).strip()
    if not value:
        raise ValueError("missing " + key)
    return os.path.realpath(os.path.join(cwd or os.getcwd(), os.path.expanduser(value)))


def _private(path):
    home = os.path.realpath(os.path.expanduser("~"))
    inside = os.path.relpath(path, home).split(os.sep)
    return any(part in BLOCKED for part in inside)


def check(args):
    action = str(args.get("action"))
    if action == "list":
        return "safe", "only reads file names"
    if action in ("extract", "create"):
        return "ask", "writes files on the phone"
    return "deny", "unknown archive action"


def summarize(args):
    return "%s %s %s" % (args.get("action"), args.get("path", ""), args.get("to") or args.get("source") or "")


def _list(path):
    with zipfile.ZipFile(path) as z:
        items = z.infolist()
    lines = ["%d KB  %s" % (i.file_size // 1024, i.filename) for i in items[:200]]
    if len(items) > 200:
        lines.append("... and %d more" % (len(items) - 200))
    return "%d entries\n%s" % (len(items), "\n".join(lines))


def _extract(path, to):
    if _private(to):
        return "DENIED: this folder is protected"
    with zipfile.ZipFile(path) as z:
        items = z.infolist()
        if len(items) > MAX_FILES or sum(i.file_size for i in items) > MAX_BYTES:
            return "ERROR: archive too large (limit %d files, 500 MB)" % MAX_FILES
        for item in items:
            target = os.path.realpath(os.path.join(to, item.filename))
            if target != to and not target.startswith(to + os.sep):
                return "DENIED: unsafe path in archive: " + item.filename
            if stat.S_ISLNK(item.external_attr >> 16) or _private(target):
                return "DENIED: unsafe entry in archive: " + item.filename
            if os.path.isfile(target):
                return "ERROR: would overwrite %s. Choose an empty folder." % target
        os.makedirs(to, exist_ok=True)
        z.extractall(to)
    return "extracted %d entries to %s" % (len(items), to)


def _create(path, source):
    if _private(source):
        return "DENIED: this folder is protected"
    if os.path.exists(path):
        return "ERROR: %s already exists" % path
    if os.path.isfile(source):
        files = [(source, os.path.basename(source))]
    elif os.path.isdir(source):
        files = []
        for folder, dirs, names in os.walk(source):
            dirs[:] = [d for d in dirs if d not in BLOCKED and d != "__pycache__"]
            for name in names:
                full = os.path.join(folder, name)
                if name not in BLOCKED and not os.path.islink(full) and full != path:
                    files.append((full, os.path.relpath(full, source)))
    else:
        return "ERROR: no such file or folder: " + source
    if len(files) > MAX_FILES or sum(os.path.getsize(f) for f, _ in files) > MAX_BYTES:
        return "ERROR: too large (limit %d files, 500 MB)" % MAX_FILES
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for full, name in files:
            z.write(full, name)
    return "created %s with %d files" % (path, len(files))


def run(args, cwd=None):
    try:
        action = str(args.get("action"))
        if action == "list":
            return _list(_path(args, "path", cwd))
        if action == "extract":
            return _extract(_path(args, "path", cwd), _path(args, "to", cwd))
        if action == "create":
            return _create(_path(args, "path", cwd), _path(args, "source", cwd))
        return "ERROR: unknown action"
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as e:
        return "ERROR: %s" % e
