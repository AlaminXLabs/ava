"""More for the official WhatsApp: files, voice, templates, 24 hour window, usage, health."""
import json
import mimetypes
import os
import re
import secrets
import time
import urllib.error
import urllib.request

from .cronlib import HOME

DIR = HOME / "whatsapp"
USAGE = DIR / "usage.json"
SEEN = DIR / "cloud_seen.json"
FILES = os.path.expanduser("~/share/whatsapp")
KINDS = ("image", "document", "audio", "video")


def _cloud():
    from . import wa_cloud
    return wa_cloud


def _read(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def _write(path, data):
    DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def record(status):
    """Count what Meta reports for each sent message."""
    data = _read(USAGE, {})
    month = data.setdefault(time.strftime("%Y-%m"), {})
    pricing = status.get("pricing") or {}
    if status.get("status") == "sent" and pricing:
        name = "%s / %s" % (pricing.get("category", "?"), pricing.get("type", "?"))
        month[name] = month.get(name, 0) + 1
    for error in status.get("errors") or []:
        name = "failed %s" % error.get("code")
        month[name] = month.get(name, 0) + 1
    _write(USAGE, data)


def usage():
    month = _read(USAGE, {}).get(time.strftime("%Y-%m"), {})
    lines = ["%s: %d" % item for item in sorted(month.items())]
    return ("This month (type 'regular' is charged by Meta; see Meta billing for the price):\n"
            + ("\n".join(lines) or "nothing yet"))


def health():
    cloud = _cloud()
    data = cloud.load()
    if not data.get("token"):
        return "Official WhatsApp is not set up."
    last = _read(DIR / "last_webhook.json", {}).get("at")
    seen = time.strftime("%d-%m %H:%M", time.localtime(last)) if last else "never"
    try:
        info = cloud.graph(data["id"] + "?fields=display_phone_number,verified_name,quality_rating",
                           data["token"])
    except urllib.error.HTTPError as error:
        return "Meta says HTTP %s (the token may have expired). Last webhook: %s" % (error.code, seen)
    except OSError:
        return "No internet. Last webhook: " + seen
    return "Number %s (%s), quality %s. Last webhook: %s" % (
        info.get("display_phone_number"), info.get("verified_name"), info.get("quality_rating"), seen)


def download(media_id, name):
    cloud = _cloud()
    token = cloud.load()["token"]
    info = cloud.graph(media_id, token)
    if int(info.get("file_size") or 0) > 25 * 1024 * 1024:
        raise ValueError("file is larger than 25 MB")
    ext = mimetypes.guess_extension(str(info.get("mime_type", "")).split(";")[0]) or ""
    if str(info.get("mime_type", "")).startswith("audio/ogg"):
        ext = ".ogg"
    safe = re.sub(r"[^\w.-]", "_", os.path.basename(name or "file"))[-60:].lstrip(".")
    os.makedirs(FILES, exist_ok=True)
    path = os.path.join(FILES, "%s_%s%s" % (int(time.time()), safe, "" if "." in safe else ext))
    request = urllib.request.Request(info["url"], headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(request, timeout=120) as reply, open(path, "wb") as out:
        out.write(reply.read(25 * 1024 * 1024 + 1))
    return path


def upload(path):
    cloud = _cloud()
    data = cloud.load()
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    edge = "----ava" + secrets.token_hex(12)
    name = re.sub(r'["\r\n]', "_", os.path.basename(path))
    with open(path, "rb") as f:
        content = f.read()
    head = ("--%s\r\nContent-Disposition: form-data; name=\"messaging_product\"\r\n\r\nwhatsapp\r\n"
            "--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"%s\"\r\n"
            "Content-Type: %s\r\n\r\n") % (edge, edge, name, mime)
    body = head.encode() + content + ("\r\n--%s--\r\n" % edge).encode()
    request = urllib.request.Request(
        cloud.GRAPH + data["id"] + "/media", data=body,
        headers={"Authorization": "Bearer " + data["token"],
                 "Content-Type": "multipart/form-data; boundary=" + edge})
    with urllib.request.urlopen(request, timeout=180) as reply:
        return json.loads(reply.read().decode())["id"], mime


def attach(cloud_module):
    plain_take = cloud_module.Cloud.take

    def take(self, payload):
        _write(DIR / "last_webhook.json", {"at": time.time()})
        seen = _read(SEEN, [])
        self.seen.update(seen)
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for status in value.get("statuses", []):
                    record(status)
                for m in value.get("messages", []):
                    kind = m.get("type")
                    if (kind not in KINDS or m.get("from") != self.data["owner"]
                            or m.get("id") in self.seen
                            or time.time() - int(m.get("timestamp", 0)) > 600):
                        continue
                    self.seen.add(m.get("id"))
                    media = m.get(kind) or {}
                    try:
                        path = download(media.get("id"), media.get("filename") or kind)
                        if kind == "audio":
                            from .tools import mediakit
                            from pathlib import Path
                            text = mediakit._transcribe(Path(path)).strip()
                            os.remove(path)
                        else:
                            text = "I sent a %s. It is saved at %s. %s" % (kind, path, media.get("caption", ""))
                    except Exception as error:
                        self.send(m["from"], "ফাইলটা নিতে পারিনি: %s" % str(error)[:200])
                        continue
                    if text:
                        self.q.put({"type": "message", "from": m["from"], "text": text})
        plain_take(self, payload)
        _write(SEEN, sorted(self.seen)[-500:])

    cloud_module.Cloud.take = take
