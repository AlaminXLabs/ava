"""Tool: read, extract and remember the owner's files."""
import os
import sqlite3
import zipfile

from .. import library

NAME = "library"
DESCRIPTION = ('Files the owner gives (txt, md, json, code, pdf, docx, zip). args: {"do": "add|extract|read|search|'
               'list|remove", "path": "...", "part": 1, "query": "...", "number": 1}. add = learn from it; '
               'extract = write all its text to a .txt file; read = read it part by part (use this when the '
               'file contains the task to do); search = find examples already learned.')


def check(args):
    do = args.get("do")
    if do in ("list", "search"):
        return "safe", "reads the library"
    if do in ("add", "extract", "read"):
        real = os.path.realpath(os.path.expanduser(str(args.get("path", ""))))
        if real.startswith(os.path.realpath(str(library.INBOX)) + os.sep):
            return "safe", "a file you sent"
        return "ask", "reads a file and shows its text to the AI model"
    if do == "remove":
        return "ask", "removes from the library"
    return "deny", "do is add, extract, read, search, list or remove"


def summarize(args):
    return "library %s %s" % (args.get("do"), args.get("path") or args.get("query") or args.get("number") or "")


def run(args, cwd=None):
    do = args.get("do")
    try:
        if do == "add":
            return library.add(args.get("path", ""))
        if do == "list":
            return library.listing()
        if do == "search":
            return library.search(args.get("query", "")) or "nothing found"
        if do == "remove":
            return library.remove(args.get("number"))
        parts = library.extract(args.get("path", ""))
        text = "\n\n".join("===== %s =====\n%s" % p for p in parts)
        if do == "extract":
            out = library.INBOX / "text"
            out.mkdir(parents=True, exist_ok=True)
            target = out / (library.Path(str(args["path"])).stem + ".txt")
            target.write_text(text)
            return "%d files, %d letters written to %s" % (len(parts), len(text), target)
        size = 3500
        total = max(1, (len(text) + size - 1) // size)
        part = min(max(int(args.get("part") or 1), 1), total)
        return "part %d of %d\n%s" % (part, total, text[(part - 1) * size:part * size])
    except (OSError, ValueError, TypeError, sqlite3.Error, zipfile.BadZipFile) as error:
        return "ERROR: %s" % error


try:
    from .. import fast2
    fast2.WORDS[NAME] = "file|pdf|zip|json|txt|docx|library|example|ফাইল|শেখ|উদাহরণ|লাইব্রেরি|জিপ"
except (ImportError, AttributeError):
    pass
