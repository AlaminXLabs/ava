"""Earlier chats."""
import shutil
from pathlib import Path

from .. import memorydb

NAME = "session"
TOOLSET = "memory"
DESCRIPTION = 'Search earlier chats or show status. args: {"action": "search|status", "query": "words"}'


def check(args):
    return "safe", "reads AVA's own records"


def summarize(args):
    return "%s %s" % (args.get("action"), args.get("query", ""))


def run(args, cwd=None):
    try:
        if args.get("action") == "status":
            return "Free storage %.1f GB\n%s" % (
                shutil.disk_usage(str(Path.home())).free / 1e9, memorydb.stats())
        rows = memorydb.recall(str(args.get("query", "")), "owner", 10, skip_recent=False)
        return "\n".join("%s %s: %s" % (ts, role, text[:300]) for ts, role, text in rows) or "nothing found"
    except Exception as e:
        return "ERROR: %s" % e
