"""Shared part of the tool packs: one tool entry per pack, many small tools inside."""
import datetime as dt
import os
import re
from pathlib import Path

PRIVATE = (".ssh", ".ava", ".termux", ".gnupg", ".env", ".git", ".netrc", "config.java")
SECRET_NAME = re.compile(r"(token|secret|passw|credential|keystore|\.pem$|\.key$|\.jks$)", re.I)


def num(a, key, default=None):
    value = a.get(key, default)
    if value is None or value == "":
        raise ValueError("missing '%s'" % key)
    value = str(value).translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")).replace(",", "")
    number = float(value)
    if number != number or abs(number) > 1e18:
        raise ValueError("number too large")
    return int(number) if number.is_integer() else number


def whole(a, key, low=0, high=10 ** 12, default=None):
    value = int(num(a, key, default))
    if not low <= value <= high:
        raise ValueError("'%s' must be %d to %d" % (key, low, high))
    return value


def nums(a, key="numbers"):
    values = a.get(key)
    if isinstance(values, str):
        values = [v for v in re.split(r"[\s,]+", values) if v]
    if not values or len(values) > 10000:
        raise ValueError("give a list in '%s'" % key)
    return [num({"v": v}, "v") for v in values]


def text(a, key="text"):
    value = a.get(key)
    if value is None or str(value) == "":
        raise ValueError("missing '%s'" % key)
    return str(value)[:100000]


def items(a, key="items"):
    values = a.get(key)
    if isinstance(values, str):
        values = [v.strip() for v in re.split(r"[\n,]+", values) if v.strip()]
    if not values or len(values) > 1000:
        raise ValueError("give a list in '%s'" % key)
    return [str(v) for v in values]


def date(a, key="date"):
    return dt.datetime.strptime(str(a.get(key, "")).strip(), "%Y-%m-%d").date()


def show(value):
    if isinstance(value, float):
        return "%.10g" % round(value, 6)
    if isinstance(value, (list, tuple)):
        return ", ".join(show(v) for v in value) or "(none)"
    if isinstance(value, dict):
        return "\n".join("%s: %s" % (k, show(v)) for k, v in value.items()) or "(none)"
    return str(value)


def private(path):
    parts = [p.lower() for p in Path(path).parts]
    return any(p in PRIVATE for p in parts) or bool(SECRET_NAME.search(Path(path).name))


def safe_path(value, cwd=None):
    if not value:
        raise ValueError("missing 'path'")
    full = os.path.realpath(os.path.join(cwd or os.getcwd(), os.path.expanduser(str(value))))
    roots = [os.path.realpath(str(Path.home())), os.path.realpath(cwd or os.getcwd())]
    if not any(full == r or full.startswith(r + os.sep) for r in roots):
        raise ValueError("only files in your home folder")
    if private(full):
        raise ValueError("private file, not opened")
    return Path(full)


def pack(space, name, title, words, table):
    """Fill a tool module. table: {tool: (function, "arguments", sample)}"""
    def check(args):
        if str(args.get("tool")) not in table:
            return "deny", "unknown tool; choose one of: " + ", ".join(table)
        return "safe", "only calculates or reads"

    def summarize(args):
        return "%s %s" % (args.get("tool"), str({k: v for k, v in args.items() if k != "tool"})[:200])

    def run(args, cwd=None):
        entry = table.get(str(args.get("tool")))
        if not entry:
            return "ERROR: unknown tool"
        try:
            return show(entry[0](dict(args, _cwd=cwd)))[:4000]
        except ZeroDivisionError:
            return "ERROR: cannot divide by zero"
        except (ValueError, KeyError, IndexError, TypeError, OverflowError, OSError, RecursionError) as e:
            return "ERROR: %s" % e

    space.update(NAME=name, TOOLSET="toolbox", TOOLS=table, check=check, summarize=summarize, run=run,
                 DESCRIPTION='%s. args: {"tool": <name>, ...}. %s' % (
                     title, "; ".join("%s {%s}" % (k, v[1]) for k, v in table.items())))
    try:
        from . import fast2
        fast2.WORDS[name] = words
    except (ImportError, AttributeError):
        pass
