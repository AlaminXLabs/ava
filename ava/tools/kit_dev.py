"""Ten developer helpers."""
import base64
import csv
import http
import ipaddress
import json
import os
import re
import socket

NAME = "kit_dev"
TOOLSET = "toolbox"
PRIVATE = (".ssh", ".ava", ".termux", ".git", ".git-credentials", ".netrc", ".env")
CODE = (".py", ".java", ".kt", ".js", ".ts", ".html", ".css", ".xml", ".sh", ".c", ".cpp", ".dart")


def _path(a, cwd_default="."):
    full = os.path.realpath(os.path.expanduser(str(a.get("path") or cwd_default)))
    if any(p in PRIVATE for p in full.split(os.sep)):
        raise ValueError("private file or folder")
    return full


def _sources(top):
    seen = 0
    for folder, dirs, names in os.walk(top):
        dirs[:] = [d for d in dirs if d not in PRIVATE and d not in ("node_modules", "build", "__pycache__")]
        for name in names:
            full = os.path.join(folder, name)
            if name.lower().endswith(CODE) and os.path.isfile(full) and os.path.getsize(full) < 1000000:
                yield full
                seen += 1
                if seen >= 3000:
                    return


def regex_test(a):
    pattern, text = str(a.get("pattern", "")), str(a.get("text", ""))
    if not pattern or len(pattern) > 200 or len(text) > 2000:
        raise ValueError("need a pattern up to 200 and text up to 2000 characters")
    if re.search(r"\([^)]*[+*][^)]*\)[+*{]", pattern):
        raise ValueError("this pattern may never finish (repeat inside repeat)")
    found = [m.group(0) for m in re.finditer(pattern, text)][:20]
    return "%d matches: %s" % (len(found), found)


def jwt_decode(a):
    parts = str(a.get("token", "")).split(".")
    if len(parts) != 3:
        raise ValueError("not a JWT")
    head, body = (json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4))) for p in parts[:2])
    return "header %s\npayload %s\n(signature NOT checked)" % (
        json.dumps(head, ensure_ascii=False), json.dumps(body, ensure_ascii=False))


def subnet(a):
    net = ipaddress.ip_network(str(a.get("cidr", "")), strict=False)
    return "network %s | mask %s | addresses %d | first %s | last %s | private %s" % (
        net.network_address, net.netmask, net.num_addresses, net[0], net[-1], net.is_private)


def port_check(a):
    port = int(a.get("port") or 0)
    if not 0 < port < 65536:
        raise ValueError("bad port")
    with socket.socket() as s:
        s.settimeout(2)
        is_open = s.connect_ex(("127.0.0.1", port)) == 0
    return "port %d on this phone is %s" % (port, "open (in use)" if is_open else "closed (free)")


def http_status(a):
    status = http.HTTPStatus(int(a.get("code") or 0))
    return "%d %s: %s" % (status, status.phrase, status.description or status.phrase)


def code_lines(a):
    totals = {}
    for full in _sources(_path(a)):
        with open(full, "rb") as f:
            count = sum(1 for _ in f)
        kind = os.path.splitext(full)[1].lower()
        files, lines = totals.get(kind, (0, 0))
        totals[kind] = (files + 1, lines + count)
    return "\n".join("%s: %d files, %d lines" % (k, f, n)
                     for k, (f, n) in sorted(totals.items(), key=lambda i: -i[1][1])) or "no code found"


def find_todos(a):
    found = []
    for full in _sources(_path(a)):
        with open(full, encoding="utf-8", errors="replace") as f:
            for number, line in enumerate(f, 1):
                if re.search(r"\b(TODO|FIXME)\b", line):
                    found.append("%s:%d %s" % (full, number, line.strip()[:100]))
                    if len(found) >= 40:
                        return "\n".join(found)
    return "\n".join(found) or "no TODO found"


def version_compare(a):
    def parts(value):
        numbers = [int(n) for n in re.findall(r"\d+", str(value))]
        if not numbers:
            raise ValueError("need versions like 1.2.3")
        return numbers + [0] * (6 - len(numbers))
    one, two = parts(a.get("first")), parts(a.get("second"))
    if one == two:
        return "the versions are equal"
    return "%s is newer" % a.get("first" if one > two else "second")


def chmod_explain(a):
    mode = str(a.get("mode", ""))
    if not re.fullmatch(r"[0-7]{3}", mode):
        raise ValueError("need a mode like 755")
    words = []
    for who, digit in zip(("owner", "group", "others"), mode):
        rights = [n for bit, n in ((4, "read"), (2, "write"), (1, "run")) if int(digit) & bit]
        words.append("%s: %s" % (who, ", ".join(rights) or "nothing"))
    return " | ".join(words)


def csv_to_json(a):
    path = _path(a)
    if os.path.getsize(path) > 1000000:
        raise ValueError("file is larger than 1 MB")
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        rows = list(csv.DictReader(f))
    return "%d rows\n%s" % (len(rows), json.dumps(rows[:30], ensure_ascii=False)[:4000])


TOOLS = {f.__name__: f for f in (regex_test, jwt_decode, subnet, port_check, http_status,
                                 code_lines, find_todos, version_compare, chmod_explain, csv_to_json)}
DESCRIPTION = (
    'Developer helpers. args: {"tool": <name>, ...}. regex_test {pattern, text}; jwt_decode '
    '{token}; subnet {cidr}; port_check {port}; http_status {code}; code_lines {path}; '
    'find_todos {path}; version_compare {first, second}; chmod_explain {mode}; csv_to_json {path}')


def check(args):
    return ("safe", "only reads") if args.get("tool") in TOOLS else ("deny", "unknown tool")


def summarize(args):
    return "kit_dev %s %s" % (args.get("tool", ""), args.get("path", ""))


def run(args, cwd=None):
    tool = TOOLS.get(args.get("tool"))
    if not tool:
        return "ERROR: unknown tool. Use: " + ", ".join(TOOLS)
    try:
        if cwd and tool.__name__ in ("code_lines", "find_todos", "csv_to_json"):
            args = dict(args, path=os.path.join(cwd, os.path.expanduser(str(args.get("path") or "."))))
        return tool(args)
    except (OSError, ValueError, TypeError, KeyError, re.error, csv.Error) as e:
        return "ERROR: %s" % e
