"""Thirty small everyday tools: websites, the phone, notes and text files."""
import difflib
import hashlib
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import time
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

from ..cronlib import HOME
from ..packbase import safe_path
from . import web
from .my_documents import folder

NAME = "handy"
TOOLSET = "toolbox"
STORE = HOME / "handy.json"


def need(a, key):
    value = str(a.get(key, "")).strip()
    if not value:
        raise ValueError("missing '%s'" % key)
    return value


def url_of(a):
    url = need(a, "url")
    return url if "://" in url else "https://" + url


def page(url, limit=1500000):
    web._public(url)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 AVA"})
    with urllib.request.urlopen(req, timeout=20) as r:
        web._public(r.geturl())
        return r.read(limit), r


def host_of(a):
    host = need(a, "host")
    host = urlparse(host if "://" in host else "https://" + host).hostname or ""
    web._public("https://" + host)
    return host


def store():
    try:
        return json.loads(STORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def keep(data):
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.chmod(str(STORE), 0o600)


def command(argv, hint):
    if not shutil.which(argv[0]):
        raise ValueError(hint)
    done = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, timeout=20)
    return done.stdout.decode("utf-8", "replace").strip()


def termux(*argv):
    return command(list(argv), "needs Termux:API (pkg install termux-api and the Termux:API app)") or "done"


def text_file(a, key="path"):
    path = safe_path(need(a, key), a.get("_cwd"))
    if not path.is_file() or path.stat().st_size > 2000000:
        raise ValueError("give a text file under 2 MB")
    return path, path.read_text(encoding="utf-8", errors="replace")


def new_file(name, text):
    folder().mkdir(parents=True, exist_ok=True)
    path = folder() / name
    if path.exists():
        path = folder() / ("%d_%s" % (time.time(), name))
    path.write_text(text, encoding="utf-8")
    return "saved: %s" % path


# websites
def site_status(a):
    began = time.time()
    _, r = page(url_of(a), 2000)
    return "up, HTTP %s in %.1f s (%s)" % (r.status, time.time() - began, r.geturl())


def http_headers(a):
    _, r = page(url_of(a), 100)
    return "\n".join("%s: %s" % (k, v[:150]) for k, v in r.headers.items())


def ssl_days(a):
    host = host_of(a)
    with socket.create_connection((host, 443), timeout=10) as raw:
        with ssl.create_default_context().wrap_socket(raw, server_hostname=host) as s:
            end = ssl.cert_time_to_seconds(s.getpeercert()["notAfter"])
    return "%s certificate ends in %d days" % (host, (end - time.time()) // 86400)


def dns_lookup(a):
    return "\n".join(sorted({i[4][0] for i in socket.getaddrinfo(host_of(a), None)}))


def public_ip(a):
    return page("https://api.ipify.org", 100)[0].decode()


def port_open(a):
    host, port = host_of(a), int(need(a, "port"))
    try:
        socket.create_connection((host, port), timeout=6).close()
        return "port %d is open" % port
    except OSError:
        return "port %d is closed or filtered" % port


def speed_test(a):
    began = time.time()
    data, _ = page("https://speed.cloudflare.com/__down?bytes=1000000", 1100000)
    seconds = max(time.time() - began, 0.01)
    return "%.2f Mbit/s (%.1f MB in %.1f s)" % (len(data) * 8 / seconds / 1e6, len(data) / 1e6, seconds)


def page_changed(a):
    url = url_of(a)
    body = page(url)[0].decode("utf-8", "replace")
    mark = hashlib.sha256(web._page_text(body, url)[0].encode()).hexdigest()
    data = store()
    before = data.setdefault("pages", {}).get(url)
    data["pages"][url] = mark
    keep(data)
    return "first look, remembered" if before is None else ("changed" if before != mark else "not changed")


def rss_read(a):
    body = page(url_of(a))[0]
    if b"<!DOCTYPE" in body or b"<!ENTITY" in body:
        raise ValueError("this feed uses XML features that are not allowed")
    rows = []
    for item in ET.fromstring(body).iter():
        if item.tag.split("}")[-1] in ("item", "entry"):
            title = next((c.text for c in item if c.tag.split("}")[-1] == "title"), "") or "?"
            link = next((c.text or c.get("href") for c in item if c.tag.split("}")[-1] == "link"), "")
            rows.append("- %s\n  %s" % (title.strip(), link or ""))
    return "\n".join(rows[:10]) or "no news items in this feed"


def page_links(a):
    url = url_of(a)
    links = web._page_text(page(url)[0].decode("utf-8", "replace"), url)[1]
    return "\n".join("%s -> %s" % row for row in links[:30]) or "no links"


def broken_links(a):
    url, bad = url_of(a), []
    links = web._page_text(page(url)[0].decode("utf-8", "replace"), url)[1][:12]
    for _, link in links:
        try:
            page(link, 100)
        except Exception as error:
            bad.append("%s (%s)" % (link, str(error)[:60]))
    return "checked %d links, %d problem\n%s" % (len(links), len(bad), "\n".join(bad))


# the phone
def ram(a):
    rows = dict(line.split(":", 1) for line in open("/proc/meminfo"))
    mb = lambda key: int(rows[key].split()[0]) // 1024
    return "RAM free %d MB of %d MB" % (mb("MemAvailable"), mb("MemTotal"))


def storage(a):
    use = shutil.disk_usage(os.path.expanduser("~"))
    return "storage free %.1f GB of %.1f GB" % (use.free / 1e9, use.total / 1e9)


def processes(a):
    out = command(["ps", "-eo", "pid,rss,comm"], "ps is not available").splitlines()[1:]
    rows = sorted((r.split(None, 2) for r in out if len(r.split(None, 2)) == 3), key=lambda r: -int(r[1]))
    return "\n".join("%s %d MB %s" % (p, int(m) // 1024, n) for p, m, n in rows[:8])


def battery(a):
    return termux("termux-battery-status")


def wifi(a):
    return termux("termux-wifi-connectioninfo")


def notify(a):
    return termux("termux-notification", "--title", "AVA", "--content", need(a, "text")[:400])


def speak(a):
    return termux("termux-tts-speak", need(a, "text")[:600])


def torch(a):
    return termux("termux-torch", "off" if str(a.get("on", "on")).lower() in ("off", "false", "0") else "on")


# notes and habits
def note_add(a):
    data = store()
    data.setdefault("notes", []).append([time.strftime("%Y-%m-%d %H:%M"), need(a, "text")[:1000]])
    data["notes"] = data["notes"][-500:]
    keep(data)
    return "note saved"


def note_find(a):
    word = str(a.get("word", "")).lower()
    rows = ["%s  %s" % tuple(n) for n in store().get("notes", []) if word in n[1].lower()]
    return "\n".join(rows[-15:]) or "no matching note"


def habit(a):
    name, data = need(a, "name")[:50], store()
    days = set(data.setdefault("habits", {}).get(name, []))
    days.add(time.strftime("%Y-%m-%d"))
    data["habits"][name] = sorted(days)[-400:]
    keep(data)
    streak, when = 0, time.time()
    while time.strftime("%Y-%m-%d", time.localtime(when)) in days:
        streak, when = streak + 1, when - 86400
    return "%s: %d days in a row, %d days in all" % (name, streak, len(days))


# text files
def diff(a):
    one, first = text_file(a)
    two, second = text_file(a, "other")
    lines = difflib.unified_diff(first.splitlines(), second.splitlines(), one.name, two.name, lineterm="")
    return "\n".join(list(lines)[:80]) or "the two files are the same"


def merge(a):
    names = a.get("paths") or []
    if len(names) < 2:
        raise ValueError("give two or more 'paths'")
    return new_file("merged.txt", "\n".join(text_file({"path": n, "_cwd": a.get("_cwd")})[1] for n in names))


def split(a):
    path, text = text_file(a)
    size = max(10, int(a.get("lines") or 300))
    lines = text.splitlines(True)
    if len(lines) > size * 40:
        raise ValueError("that would make more than 40 parts; use a bigger 'lines'")
    parts = [new_file("%s_part%d%s" % (path.stem, i // size + 1, path.suffix), "".join(lines[i:i + size]))
             for i in range(0, len(lines), size)]
    return "\n".join(parts)


def subtitle_shift(a):
    path, text = text_file(a)
    shift = float(need(a, "seconds"))

    def move(m):
        total = max(0, int(m[1]) * 3600000 + int(m[2]) * 60000 + int(m[3]) * 1000 + int(m[4]) + int(shift * 1000))
        return "%02d:%02d:%02d,%03d" % (total // 3600000, total // 60000 % 60, total // 1000 % 60, total % 1000)

    return new_file(path.stem + "_shifted.srt", re.sub(r"(\d\d):(\d\d):(\d\d),(\d{3})", move, text))


def find_contacts(a):
    text = str(a.get("text") or "") or text_file(a)[1]
    found = sorted(set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+|(?:\+?88)?01[3-9]\d{8}", text)))
    return "\n".join(found[:100]) or "no email or Bangladeshi number found"


def password_strength(a):
    word = need(a, "password")
    kinds = sum(bool(re.search(p, word)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z\d]"))
    if len(word) >= 14 and kinds >= 3:
        return "strong"
    return "medium" if len(word) >= 10 and kinds >= 2 else "weak: use 14 or more characters of mixed kinds"


TOOLS = {
    "site_status": (site_status, "url"), "http_headers": (http_headers, "url"), "ssl_days": (ssl_days, "host"),
    "dns_lookup": (dns_lookup, "host"), "public_ip": (public_ip, ""), "port_open": (port_open, "host, port"),
    "speed_test": (speed_test, ""), "page_changed": (page_changed, "url"), "rss_read": (rss_read, "url"),
    "page_links": (page_links, "url"), "broken_links": (broken_links, "url"), "ram": (ram, ""),
    "storage": (storage, ""), "processes": (processes, ""), "battery": (battery, ""), "wifi": (wifi, ""),
    "notify": (notify, "text"), "speak": (speak, "text"), "torch": (torch, "on"), "note_add": (note_add, "text"),
    "note_find": (note_find, "word"), "habit": (habit, "name"), "diff": (diff, "path, other"),
    "merge": (merge, "paths"), "split": (split, "path, lines"), "subtitle_shift": (subtitle_shift, "path, seconds"),
    "find_contacts": (find_contacts, "text or path"), "password_strength": (password_strength, "password"),
    "file_age": (lambda a: "changed %d days ago" % ((time.time() - safe_path(need(a, "path"), a.get("_cwd"))
                 .stat().st_mtime) // 86400), "path"),
    "day_note": (lambda a: note_find({"word": ""}) + "\n" + ram(a) + "\n" + storage(a), ""),
}
DESCRIPTION = ('Everyday tools. args: {"tool": <name>, ...}. ' +
               "; ".join("%s {%s}" % (k, v[1]) for k, v in TOOLS.items()))


def check(args):
    if str(args.get("tool")) not in TOOLS:
        return "deny", "unknown tool; choose one of: " + ", ".join(TOOLS)
    return "safe", "reads, or makes a new file in the AVA folder"


def summarize(args):
    return str(args.get("tool"))


def run(args, cwd=None):
    try:
        return str(TOOLS[str(args.get("tool"))][0](dict(args, _cwd=cwd)))[:4000]
    except Exception as error:
        return "ERROR: %s" % str(error)[:300]
