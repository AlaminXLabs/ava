"""15 read-only file tools. Private files (keys, .ssh, .ava, .env) are refused."""
import csv
import hashlib
import os
import time

from ..packbase import num, pack, private, safe_path, text, whole

LIMIT = 5 * 1024 * 1024


def path(a, key="path"):
    return safe_path(a.get(key), a.get("_cwd"))


def content(a, key="path"):
    p = path(a, key)
    if p.stat().st_size > LIMIT:
        raise ValueError("file is larger than 5 MB")
    return p.read_text(encoding="utf-8", errors="replace")


def walk(a):
    top, count = path(a), 0
    for folder, dirs, names in os.walk(str(top)):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__")]
        for name in names:
            full = os.path.join(folder, name)
            if private(full) or os.path.islink(full):
                continue
            count += 1
            if count > 20000:
                return
            yield full


def digest(p):
    h = hashlib.sha256()
    with open(str(p), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def size_text(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return "%.1f %s" % (n, unit)
        n /= 1024


def duplicates(a):
    sizes, out = {}, []
    for f in walk(a):
        sizes.setdefault(os.path.getsize(f), []).append(f)
    for size, group in sizes.items():
        if size and len(group) > 1 and size <= 50 * LIMIT:
            seen = {}
            for f in group:
                seen.setdefault(digest(f), []).append(f)
            out += [" = ".join(v) for v in seen.values() if len(v) > 1]
    return "\n".join(out[:30]) or "no duplicates"


def rows(a):
    data = list(csv.DictReader(content(a).splitlines()))
    if not data:
        raise ValueError("no rows")
    return data


def tree(a):
    top = str(path(a))
    return "\n".join(os.path.relpath(f, top) for f in sorted(walk(a))[:100]) or "(empty)"


F, C, DIR = {"path": "a.csv"}, {"path": "a.csv", "column": "n"}, {"path": "."}
TOOLS = {
    "file_info": (lambda a: (lambda s: {"size": size_text(s.st_size), "changed": time.ctime(s.st_mtime)})(
        path(a).stat()), "path", F),
    "line_count": (lambda a: len(content(a).splitlines()), "path", F),
    "first_lines": (lambda a: "\n".join(content(a).splitlines()[:whole(a, "count", 1, 200, 10)]), "path, count", F),
    "last_lines": (lambda a: "\n".join(content(a).splitlines()[-whole(a, "count", 1, 200, 10):]), "path, count", F),
    "find_in_file": (lambda a: "\n".join("%d: %s" % (i, l[:200]) for i, l in enumerate(content(a).splitlines(), 1)
                     if text(a, "word").lower() in l.lower()) or "not found", "path, word", dict(F, word="x")),
    "file_sha256": (lambda a: digest(path(a)), "path", F),
    "same_files": (lambda a: "same" if digest(path(a)) == digest(path(a, "other")) else "different", "path, other",
                   {"path": "a.csv", "other": "a.csv"}),
    "folder_size": (lambda a: size_text(sum(os.path.getsize(f) for f in walk(a))), "path", DIR),
    "biggest_files": (lambda a: ["%s %s" % (f, size_text(os.path.getsize(f))) for f in
                                 sorted(walk(a), key=os.path.getsize, reverse=True)[:10]], "path", DIR),
    "file_count": (lambda a: sum(1 for _ in walk(a)), "path", DIR),
    "duplicate_files": (duplicates, "path", DIR),
    "csv_columns": (lambda a: list(rows(a)[0]), "path", F),
    "csv_total": (lambda a: sum(num(r, text(a, "column"), 0) if r.get(text(a, "column")) else 0 for r in rows(a)),
                  "path, column", C),
    "csv_search": (lambda a: [str(dict(r)) for r in rows(a) if r.get(text(a, "column")) == str(a.get("value"))][:30],
                   "path, column, value", dict(C, value="1")),
    "folder_tree": (tree, "path", DIR),
}
pack(globals(), "pack_file", "File reading tools",
     r"file|folder|csv|duplicate|ফাইল|ফোল্ডার", TOOLS)
