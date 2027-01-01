"""Sixteen more offline tools: business, study, developer and file helpers."""
import base64
import colorsys
import csv
import datetime
import difflib
import hashlib
import json
import os
import urllib.parse
import uuid

from ..cronlib import HOME

NAME = "toolbox3"
TOOLSET = "toolbox"
DATA = HOME / "toolbox3.json"
PRIVATE = (".ssh", ".ava", ".termux", ".git", ".git-credentials", ".netrc", ".env")


def _num(a, key, default=None):
    value = a.get(key, default)
    if value is None or value == "":
        raise ValueError("missing " + key)
    return float(value)


def _load():
    try:
        return json.loads(DATA.read_text())
    except (OSError, ValueError):
        return {}


def _save(data):
    HOME.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(data, ensure_ascii=False))


def _path(a, key="path"):
    value = str(a.get(key, "")).strip()
    if not value:
        raise ValueError("missing " + key)
    full = os.path.realpath(os.path.expanduser(value))
    if any(p in PRIVATE for p in full.split(os.sep)):
        raise ValueError("private file or folder")
    return full


def _read(path):
    if os.path.getsize(path) > 2 * 1024 * 1024:
        raise ValueError("file is larger than 2 MB")
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return f.read()


def profit(a):
    cost, price = _num(a, "cost"), _num(a, "price")
    gain = price - cost
    return "%s %.2f | %.2f%% of cost | margin %.2f%% of price" % (
        "profit" if gain >= 0 else "loss", abs(gain),
        abs(gain) * 100 / cost if cost else 0, gain * 100 / price if price else 0)


def vat(a):
    amount, rate = _num(a, "amount"), _num(a, "rate", 15)
    if str(a.get("included", "no")).lower() in ("yes", "true", "1"):
        base = amount * 100 / (100 + rate)
        return "price %.2f + VAT %.2f = %.2f" % (base, amount - base, amount)
    extra = amount * rate / 100
    return "price %.2f + VAT %.2f = %.2f" % (amount, extra, amount + extra)


def stock(a):
    data = _load()
    items = data.setdefault("stock", {})
    do, name = str(a.get("do", "list")), str(a.get("name", "")).strip()
    if do in ("add", "sell"):
        count = _num(a, "count")
        if not name or count <= 0:
            raise ValueError("need name and a positive count")
        left = items.get(name, 0) + (count if do == "add" else -count)
        if left < 0:
            raise ValueError("only %g in stock" % items.get(name, 0))
        items[name] = left
        _save(data)
        return "%s: %g in stock" % (name, left)
    return "\n".join("%s: %g" % kv for kv in sorted(items.items())) or "stock is empty"


def attendance(a):
    data = _load()
    days = data.setdefault("attendance", {})
    do = str(a.get("do", "report"))
    if do == "mark":
        name = str(a.get("name", "")).strip()
        if not name:
            raise ValueError("missing name")
        day = str(a.get("date") or datetime.date.today())
        datetime.date.fromisoformat(day)
        marked = days.setdefault(name, [])
        if day not in marked:
            marked.append(day)
            _save(data)
        return "%s present on %s" % (name, day)
    month = str(a.get("month") or str(datetime.date.today())[:7])
    return "\n".join("%s: %d days" % (n, sum(d.startswith(month) for d in v))
                     for n, v in sorted(days.items())) or "no attendance saved"


def countdown(a):
    target = datetime.date.fromisoformat(str(a.get("date", "")))
    left = (target - datetime.date.today()).days
    if left == 0:
        return "it is today"
    return "%d days %s" % (abs(left), "left" if left > 0 else "ago")


def cgpa(a):
    """results: [[gpa, credits], ...]"""
    rows = [(float(g), float(c)) for g, c in a.get("results") or []]
    credits = sum(c for _, c in rows)
    if not credits:
        raise ValueError("need results: [[gpa, credits], ...]")
    return "CGPA %.2f over %g credits" % (sum(g * c for g, c in rows) / credits, credits)


def json_format(a):
    text = _read(_path(a)) if a.get("path") else str(a.get("text", ""))
    return json.dumps(json.loads(text), ensure_ascii=False, indent=2)[:4000]


def b64(a):
    text = str(a.get("text", ""))
    if a.get("do") == "decode":
        return base64.b64decode(text, validate=True).decode("utf-8", "replace")
    return base64.b64encode(text.encode()).decode()


def file_hash(a):
    digest = hashlib.sha256()
    with open(_path(a), "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            digest.update(part)
    return "sha256 " + digest.hexdigest()


def new_uuid(a):
    return "\n".join(str(uuid.uuid4()) for _ in range(max(1, min(int(_num(a, "count", 1)), 20))))


def timestamp(a):
    value = a.get("value")
    if value in (None, ""):
        now = datetime.datetime.now()
        return "%d | %s" % (now.timestamp(), now.strftime("%Y-%m-%d %H:%M:%S"))
    return datetime.datetime.fromtimestamp(float(value)).strftime("%Y-%m-%d %H:%M:%S")


def color(a):
    code = str(a.get("hex", "")).lstrip("#")
    if len(code) != 6:
        raise ValueError("need a color like #1A73E8")
    r, g, b = (int(code[i:i + 2], 16) for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return "rgb(%d, %d, %d) | hsl(%.0f, %.0f%%, %.0f%%) | Android 0xFF%s" % (
        r, g, b, h * 360, s * 100, l * 100, code.upper())


def url(a):
    text = str(a.get("text", ""))
    return urllib.parse.unquote(text) if a.get("do") == "decode" else urllib.parse.quote(text, safe="")


def diff(a):
    old, new = _path(a, "old"), _path(a, "new")
    lines = difflib.unified_diff(_read(old).splitlines(), _read(new).splitlines(),
                                 old, new, lineterm="")
    return "\n".join(lines)[:4000] or "the files are the same"


def csv_sum(a):
    rows = list(csv.DictReader(_read(_path(a)).splitlines()))
    column = str(a.get("column", ""))
    if not rows or column not in rows[0]:
        raise ValueError("columns are: " + ", ".join(rows[0] if rows else []))
    values, skipped = [], 0
    for row in rows:
        try:
            values.append(float(str(row[column]).replace(",", "")))
        except ValueError:
            skipped += 1
    return "rows %d | sum %g | average %.2f | skipped %d" % (
        len(values), sum(values), sum(values) / len(values) if values else 0, skipped)


def folder_size(a):
    top = _path(a)
    if not os.path.isdir(top):
        raise ValueError("not a folder")
    total = count = 0
    for folder, _, names in os.walk(top):
        for name in names:
            full = os.path.join(folder, name)
            if not os.path.islink(full):
                total += os.path.getsize(full)
                count += 1
    return "%d files, %.1f MB" % (count, total / 1e6)


TOOLS = {f.__name__: f for f in (profit, vat, stock, attendance, countdown, cgpa, json_format,
                                 b64, file_hash, new_uuid, timestamp, color, url, diff,
                                 csv_sum, folder_size)}
DESCRIPTION = (
    'More tools. args: {"tool": <name>, ...}. profit {cost, price}; vat {amount, rate, included}; '
    'stock {do: add|sell|list, name, count}; attendance {do: mark|report, name, date, month}; '
    'countdown {date: YYYY-MM-DD}; cgpa {results: [[gpa, credits]]}; json_format {text or path}; '
    'b64 {text, do: encode|decode}; file_hash {path}; new_uuid {count}; timestamp {value}; '
    'color {hex}; url {text, do: encode|decode}; diff {old, new}; csv_sum {path, column}; '
    'folder_size {path}')


def check(args):
    return ("safe", "local helper") if args.get("tool") in TOOLS else ("deny", "unknown tool")


def summarize(args):
    return "toolbox3 %s" % args.get("tool", "")


def run(args, cwd=None):
    tool = TOOLS.get(args.get("tool"))
    if not tool:
        return "ERROR: unknown tool. Use: " + ", ".join(TOOLS)
    try:
        if cwd:
            args = dict(args)
            for key in ("path", "old", "new"):
                if args.get(key):
                    args[key] = os.path.join(cwd, os.path.expanduser(str(args[key])))
        return tool(args)
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as e:
        return "ERROR: %s" % e
