"""15 data and web format tools."""
import csv
import hashlib
import html
import io
import ipaddress
import json
import re
import urllib.parse
import zlib

from ..packbase import pack, text, whole


def data(a):
    value = a.get("json")
    return json.loads(value) if isinstance(value, str) else value


def json_get(a):
    node = data(a)
    for key in text(a, "path").split("."):
        node = node[int(key)] if isinstance(node, list) else node[key]
    return json.dumps(node, ensure_ascii=False)


def to_csv(a):
    rows = data(a)
    keys = sorted({k for row in rows for k in row})
    out = io.StringIO()
    writer = csv.DictWriter(out, keys, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def bump(a):
    parts = [int(x) for x in text(a, "version").lstrip("v").split(".")]
    parts = (parts + [0, 0])[:3]
    i = {"major": 0, "minor": 1, "patch": 2}[str(a.get("part", "patch"))]
    return ".".join(map(str, parts[:i] + [parts[i] + 1] + [0] * (2 - i)))


def markdown(a):
    out = []
    for line in html.escape(text(a)).splitlines():
        line = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
        head = re.match(r"(#{1,3})\s+(.*)", line)
        if head:
            line = "<h%d>%s</h%d>" % (len(head[1]), head[2], len(head[1]))
        elif line.startswith("- "):
            line = "<li>%s</li>" % line[2:]
        elif line:
            line = "<p>%s</p>" % line
        out.append(line)
    return "\n".join(out)


def ip_info(a):
    ip = ipaddress.ip_address(text(a, "ip"))
    return {"version": ip.version, "private": ip.is_private, "loopback": ip.is_loopback}


U = {"url": "https://a.com:8080/p?x=1&y=2#f"}
J = {"json": '{"a":{"b":[5]}}'}
TOOLS = {
    "json_pretty": (lambda a: json.dumps(data(a), indent=2, ensure_ascii=False), "json", J),
    "json_small": (lambda a: json.dumps(data(a), separators=(",", ":"), ensure_ascii=False), "json", J),
    "json_get": (json_get, "json, path like a.b.0", dict(J, path="a.b.0")),
    "json_to_csv": (to_csv, "json (list of objects)", {"json": '[{"a":1}]'}),
    "strip_html": (lambda a: html.unescape(re.sub(r"<[^>]*>", " ", text(a))).strip(), "text", {"text": "<b>hi</b>"}),
    "url_parts": (lambda a: (lambda u: {"scheme": u.scheme, "host": u.hostname, "port": u.port, "path": u.path,
                                        "query": u.query})(urllib.parse.urlsplit(text(a, "url"))), "url", U),
    "query_values": (lambda a: dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(text(a, "url")).query)), "url", U),
    "ip_info": (ip_info, "ip", {"ip": "192.168.0.1"}),
    "hex_to_rgb": (lambda a: list(bytes.fromhex(text(a, "colour").lstrip("#"))), "colour", {"colour": "#ff8000"}),
    "rgb_to_hex": (lambda a: "#%02x%02x%02x" % tuple(whole(a, k, 0, 255) for k in "rgb"), "r, g, b",
                   {"r": 255, "g": 128, "b": 0}),
    "hash_text": (lambda a: hashlib.new(str(a.get("kind", "sha256")), text(a).encode()).hexdigest(),
                  "text, kind sha256|sha1|md5", {"text": "a"}),
    "crc32": (lambda a: "%08x" % zlib.crc32(text(a).encode()), "text", {"text": "a"}),
    "next_version": (bump, "version, part major|minor|patch", {"version": "1.2.3", "part": "minor"}),
    "email_check": (lambda a: "looks right" if re.fullmatch(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+", text(a, "email"))
                    else "looks wrong", "email", {"email": "a@b.com"}),
    "markdown_to_html": (markdown, "text", {"text": "# t\n- a\n**b**"}),
}
pack(globals(), "pack_web", "Data and web format tools",
     r"json|csv|html|url|ip address|hash|markdown|version", TOOLS)
