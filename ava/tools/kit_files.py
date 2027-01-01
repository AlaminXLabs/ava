"""Ten time and file helpers."""
import calendar
import collections
import datetime
import os
import shutil
import time

NAME = "kit_files"
TOOLSET = "toolbox"
PRIVATE = (".ssh", ".ava", ".termux", ".git", ".git-credentials", ".netrc", ".env")


def _clock(value):
    return datetime.datetime.strptime(str(value).strip(), "%H:%M")


def _span(start, end):
    return int((_clock(end) - _clock(start)).total_seconds() // 60) % 1440


def time_diff(a):
    minutes = _span(a.get("from"), a.get("to"))
    return "%d hours %d minutes" % divmod(minutes, 60)


def add_time(a):
    moved = _clock(a.get("time")) + datetime.timedelta(
        hours=float(a.get("hours") or 0), minutes=float(a.get("minutes") or 0))
    return moved.strftime("%H:%M")


def work_hours(a):
    shifts = a.get("shifts") or []
    if not shifts:
        raise ValueError('need shifts: [["09:00", "17:00"], ...]')
    total = sum(_span(start, end) for start, end in shifts)
    return "%d shifts | %d hours %d minutes" % ((len(shifts),) + divmod(total, 60))


def month_calendar(a):
    today = datetime.date.today()
    return calendar.TextCalendar(calendar.SATURDAY).formatmonth(
        int(a.get("year") or today.year), int(a.get("month") or today.month))


def working_days(a):
    start = datetime.date.fromisoformat(str(a.get("from")))
    end = datetime.date.fromisoformat(str(a.get("to")))
    if not 0 <= (end - start).days <= 3660:
        raise ValueError("'to' must be after 'from', within 10 years")
    off = {int(d) for d in a.get("off") or [4]}  # Monday is 0, Friday is 4
    days = sum((start + datetime.timedelta(i)).weekday() not in off
               for i in range((end - start).days + 1))
    return "%d working days (public holidays not counted out)" % days


def _folder(a):
    top = os.path.realpath(os.path.expanduser(str(a.get("path") or ".")))
    if any(p in PRIVATE for p in top.split(os.sep)):
        raise ValueError("private folder")
    if not os.path.isdir(top):
        raise ValueError("not a folder: " + top)
    return top


def _walk(top):
    seen = 0
    for folder, dirs, names in os.walk(top):
        dirs[:] = [d for d in dirs if d not in PRIVATE]
        yield folder, dirs, [n for n in names if n not in PRIVATE]
        seen += len(names) + 1
        if seen > 20000:
            return


def find_file(a):
    word = str(a.get("name", "")).lower()
    if not word:
        raise ValueError("missing name")
    hits = [os.path.join(f, n) for f, _, names in _walk(_folder(a)) for n in names if word in n.lower()]
    return "\n".join(hits[:40]) or "no file found"


def recent_files(a):
    since = time.time() - float(a.get("days") or 1) * 86400
    found = []
    for folder, _, names in _walk(_folder(a)):
        for name in names:
            full = os.path.join(folder, name)
            if os.path.isfile(full) and os.path.getmtime(full) >= since:
                found.append((os.path.getmtime(full), full))
    return "\n".join(f for _, f in sorted(found, reverse=True)[:30]) or "no recent file"


def file_types(a):
    count, size = collections.Counter(), collections.Counter()
    for folder, _, names in _walk(_folder(a)):
        for name in names:
            full = os.path.join(folder, name)
            if os.path.isfile(full):
                kind = os.path.splitext(name)[1].lower() or "(none)"
                count[kind] += 1
                size[kind] += os.path.getsize(full)
    return "\n".join("%s: %d files, %.1f MB" % (k, count[k], v / 1e6)
                     for k, v in size.most_common(20)) or "empty folder"


def empty_folders(a):
    top = _folder(a)
    found = [f for f in (os.path.join(top, d) for d in os.listdir(top))
             if os.path.isdir(f) and not os.path.islink(f) and not os.listdir(f)]
    return "\n".join(found[:50]) or "no empty folder"


def backup_file(a):
    path = os.path.realpath(os.path.expanduser(str(a.get("path", ""))))
    if any(p in PRIVATE for p in path.split(os.sep)):
        raise ValueError("private file")
    if not os.path.isfile(path):
        raise ValueError("no such file: " + path)
    base, ending = os.path.splitext(path)
    copy = "%s_%s%s" % (base, time.strftime("%Y%m%d_%H%M%S"), ending)
    if os.path.exists(copy):
        raise ValueError("a backup from this second already exists")
    shutil.copy2(path, copy)
    return "backup saved: " + copy


TOOLS = {f.__name__: f for f in (time_diff, add_time, work_hours, month_calendar, working_days,
                                 find_file, recent_files, file_types, empty_folders, backup_file)}
DESCRIPTION = (
    'Time and file helpers. args: {"tool": <name>, ...}. time_diff {from: HH:MM, to}; add_time '
    '{time, hours, minutes}; work_hours {shifts: [[start, end]]}; month_calendar {year, month}; '
    'working_days {from: YYYY-MM-DD, to, off: [4]}; find_file {name, path}; recent_files '
    '{path, days}; file_types {path}; empty_folders {path}; backup_file {path}')


def check(args):
    if args.get("tool") == "backup_file":
        return "ask", "makes a copy of a file"
    return ("safe", "only reads") if args.get("tool") in TOOLS else ("deny", "unknown tool")


def summarize(args):
    return "kit_files %s %s" % (args.get("tool", ""), args.get("path", ""))


def run(args, cwd=None):
    tool = TOOLS.get(args.get("tool"))
    if not tool:
        return "ERROR: unknown tool. Use: " + ", ".join(TOOLS)
    try:
        if cwd and tool.__name__ in ("find_file", "recent_files", "file_types",
                                     "empty_folders", "backup_file"):
            args = dict(args, path=os.path.join(cwd, os.path.expanduser(str(args.get("path") or "."))))
        return tool(args)
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as e:
        return "ERROR: %s" % e
