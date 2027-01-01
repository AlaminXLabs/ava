"""Updates through GitHub: tell only those who lack one, once; the owner publishes by saying so.

The newest package is described by updates/latest.json in AVA's GitHub repository.
"""
import base64
import hashlib
import io
import json
import os
import re
import time
import urllib.request
import zipfile

from . import version
from .cronlib import HOME

REPO = "AlaminXLabs/ava"
RAW = "https://raw.githubusercontent.com/%s/HEAD/updates/" % REPO
FILE = re.compile(r"^AVA_[A-Za-z0-9_]+_Update\.zip$")
LIMIT = 20 * 1024 * 1024
EVERY = 1800


def number(text):
    """'3.10' -> (3, 10); anything else -> ()."""
    text = str(text)
    return tuple(int(x) for x in text.split(".")) if re.match(r"^\d{1,4}(\.\d{1,4}){0,3}$", text) else ()


def newer(other):
    return number(other) > number(version.NUMBER)


def zip_version(path):
    """The version written in a package, or '' for an old package without one."""
    try:
        with zipfile.ZipFile(str(path)) as z:
            for name in z.namelist():
                if name.count("/") == 1 and name.endswith("/update.json"):
                    return str(json.loads(z.read(name).decode("utf-8")).get("version", ""))
    except (OSError, ValueError, KeyError, AttributeError, zipfile.BadZipFile):
        pass
    return ""


def fetch(name, limit):
    req = urllib.request.Request(RAW + name, headers={"User-Agent": "ava-agent", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("file too big")
    return data


def latest():
    """-> the published record, or None."""
    try:
        data = json.loads(fetch("latest.json", 20000).decode("utf-8"))
        if number(data["version"]) and FILE.match(data["file"]) and len(data["sha256"]) == 64:
            return data
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def check(updates, tell, force=False):
    """Look at GitHub now and then; speak once per version, and only if we lack it."""
    data = updates.load()
    if not force and time.time() - data.get("remote_at", 0) < EVERY:
        return
    data["remote_at"] = time.time()
    updates.save(data)
    item = latest()
    if not item or not newer(item["version"]) or data.get("told_version") == item["version"]:
        return
    if any(zip_version(row[0]) == item["version"] for row in updates.waiting()):
        return
    data["told_version"] = item["version"]
    updates.save(data)
    tell("নতুন আপডেট এসেছে: ভার্সন %s\n%s\nইনস্টল করতে শুধু বলুন: আপডেট করো"
         % (item["version"], str(item.get("notes", ""))[:300]))


def install(updates):
    """Install what is new: a package from Download first, otherwise the one on GitHub."""
    if not updates.waiting():
        item = latest()
        if not item or not newer(item["version"]):
            return "আপনার AVA-তে সবচেয়ে নতুন আপডেটই আছে (%s)।" % version.NUMBER
        try:
            blob = fetch(item["file"], LIMIT)
        except (OSError, ValueError) as error:
            return "GitHub থেকে নামাতে পারিনি: %s" % str(error)[:200]
        if hashlib.sha256(blob).hexdigest() != item["sha256"]:
            return "নামানো ফাইল মেলেনি, তাই ইনস্টল করিনি। একটু পরে আবার বলুন।"
        folder = HOME / "releases"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / item["file"]
        path.write_bytes(blob)
        ok, out = updates.install_one(path)
        report, good = ("ভার্সন %s ইনস্টল হয়েছে।" % item["version"], 1) if ok else ("ইনস্টল হয়নি:\n" + out, 0)
    else:
        report, good = updates.install_all()
    if good:
        updates.restart_later()
        report += "\nAVA কয়েক সেকেন্ড পরে রিস্টার্ট হবে।"
    return report


def candidate(updates):
    """The newest package in Download that carries a version. -> (path, version) or None."""
    rows = [(number(v), path, v) for path, v in ((r[0], zip_version(r[0])) for r in updates.found()) if number(v)]
    if not rows:
        return None
    _, path, v = max(rows, key=lambda row: row[0])
    return path, v


def secret_inside(blob):
    from .accounts import SECRET
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        if sum(i.file_size for i in z.infolist()) > 4 * LIMIT:
            return "too big"
        for name in z.namelist():
            if SECRET.search(z.read(name).decode("utf-8", "replace")):
                return name
    return ""


def writer():
    """-> the token of an added account that may write to the repository."""
    from . import accounts
    from .providers import github as gh
    for item in accounts.load().values():
        try:
            if gh._request(item["token"], "GET", "/repos/" + REPO, tries=2).get("permissions", {}).get("push"):
                return item["token"]
        except gh.GitHubError:
            continue
    return None


def put(token, path, blob, message):
    from .providers import github as gh
    url, payload = "/repos/%s/contents/%s" % (REPO, path), {"message": message,
                                                            "content": base64.b64encode(blob).decode()}
    try:
        payload["sha"] = gh._request(token, "GET", url, tries=2)["sha"]
    except gh.GitHubError as error:
        if "HTTP 404" not in str(error):
            raise
    gh._request(token, "PUT", url, payload, timeout=120)


def publish(path, v):
    """Upload one package so that every other AVA hears of it."""
    blob = path.read_bytes()
    name = re.sub(r" ?\(\d+\)", "", path.name)
    if not FILE.match(name) or len(blob) > LIMIT:
        return "এই ফাইলটা পাঠানো যাবে না।"
    found = secret_inside(blob)
    if found:
        return "প্যাকেজে গোপন টোকেনের মতো কিছু আছে (%s), তাই পাঠাইনি।" % found
    token = writer()
    if not token:
        return ("%s রিপোতে লেখার অনুমতি আছে এমন GitHub অ্যাকাউন্ট যোগ করা নেই। "
                "লিখুন: গিটহাব টোকেন, তারপর টোকেনটা।" % REPO)
    record = {"version": v, "file": name, "sha256": hashlib.sha256(blob).hexdigest(), "notes": ""}
    try:
        put(token, "updates/" + name, blob, "AVA update %s" % v)
        put(token, "updates/latest.json", json.dumps(record).encode(), "AVA latest %s" % v)
    except Exception as error:
        return "পাঠাতে পারিনি: %s" % str(error).replace(token, "***")[:200]
    return ("ভার্সন %s GitHub-এ দিয়েছি। যাদের AVA-তে এটা নেই তারা আধা ঘণ্টার মধ্যে "
            "একবার খবর পাবে।" % v)
