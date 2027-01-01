"""Check that names, numbers and exact phrases were written correctly."""
import os

from ..clean import clean

NAME = "textcheck"
TOOLSET = "file"
DESCRIPTION = ('Verify written text. args: {"text": "..." or "path": "file", "must": ["exact words", '
               '"model-name"]}. Reports missing items and broken characters.')


def check(args):
    path = str(args.get("path", ""))
    if any(p in (".ssh", ".ava", ".termux", ".env") for p in os.path.expanduser(path).split(os.sep)):
        return "deny", "private file"
    return "safe", "only reads"


def summarize(args):
    return "check " + str(args.get("path") or "text")


def run(args, cwd=None):
    if check(args)[0] == "deny":
        return "DENIED: private file"
    try:
        text = str(args.get("text", ""))
        if args.get("path"):
            full = os.path.join(cwd or os.getcwd(), os.path.expanduser(str(args["path"])))
            with open(full, encoding="utf-8", errors="replace") as f:
                text = f.read(200000)
        missing = [str(m) for m in args.get("must") or [] if str(m) not in text]
        broken = clean(text)[1]
    except (OSError, ValueError, TypeError) as e:
        return "ERROR: %s" % e
    if not missing and not broken:
        return "OK: everything required is there and no broken characters"
    return "ERROR: missing exactly: %s | broken characters: %d" % (missing or "none", broken)
