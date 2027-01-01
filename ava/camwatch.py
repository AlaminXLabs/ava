"""Watches the owner's own cameras and sends a message when something moves.

Cameras: an rtsp:// or http:// address, or phone:0 / phone:1 (Termux:API camera).
With a picture-capable AI model, "cam look" alerts only when the named thing is seen.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from .cronlib import HOME

FILE = HOME / "cameras.json"
NAME = re.compile(r"^[^\s/\\.]{1,30}$")
URL = re.compile(r"^(rtsp|rtsps|http|https)://\S+$|^phone:[0-3]$|^file:/\S+$", re.I)
EVERY, COOLDOWN, KEEP = 5, 60, 200


def load():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(data):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = str(FILE) + ".tmp"
    with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(temp, str(FILE))


def folder():
    from .tools.my_documents import folder as base
    out = base() / "cameras"
    out.mkdir(parents=True, exist_ok=True)
    return out


def source(url):
    if url.startswith("rtsp"):
        return ["-rtsp_transport", "tcp", "-i", url]
    return ["-i", url[5:] if url.startswith("file:") else url]


def run(argv, seconds=40):
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=seconds)
    except (OSError, subprocess.SubprocessError):
        return None


def snapshot(url, path):
    if url.startswith("phone:"):
        run(["termux-camera-photo", "-c", url[6:], str(path)])
    else:
        run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error"] + source(url) + ["-frames:v", "1", str(path)])
    return Path(path).is_file() and Path(path).stat().st_size > 0


def small(path):
    """A 64x48 grey copy of the picture, for comparing."""
    done = run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(path), "-vf", "scale=64:48",
                "-pix_fmt", "gray", "-f", "rawvideo", "-"])
    return done.stdout if done and len(done.stdout) == 64 * 48 else b""


def moved(before, after, percent):
    if not before or not after:
        return False
    changed = sum(1 for a, b in zip(before, after) if abs(a - b) > 30)
    return changed * 100 >= percent * len(after)


def clip(url, path):
    if url.startswith("phone:"):
        return False
    run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error"] + source(url)
        + ["-t", "8", "-an", "-c:v", "copy", str(path)])
    return Path(path).is_file() and 0 < Path(path).stat().st_size < 45e6


def seen(path, look):
    """-> (matches, description). Unknown counts as a match so nothing is missed silently."""
    try:
        from .tools import see
        answer = see.run({"path": str(path), "question":
                          "Is this visible in the picture: %s ? Answer YES or NO first, then describe the "
                          "picture in one Bengali sentence." % look})
    except Exception as error:
        answer = "ERROR: %s" % error
    if str(answer).startswith("ERROR"):
        return True, "(ছবি বোঝার মডেল কাজ করেনি, তাই শুধু নড়াচড়া দেখে জানালাম)"
    return not str(answer).strip().upper().startswith("NO"), str(answer)[:400]


def send_file(path, caption):
    """A photo or video to the owner on Telegram. -> True when sent."""
    from . import config
    t = config.load().get("telegram") or {}
    if not t.get("token") or not t.get("allowed_user_ids"):
        return False
    video = str(path).endswith(".mp4")
    method, field = ("sendVideo", "video") if video else ("sendPhoto", "photo")
    edge = "----avacam"
    head = "".join('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (edge, k, v)
                   for k, v in (("chat_id", t["allowed_user_ids"][0]), ("caption", caption[:900])))
    head += ('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\n'
             "Content-Type: application/octet-stream\r\n\r\n" % (edge, field, "v.mp4" if video else "p.jpg"))
    body = head.encode() + Path(path).read_bytes() + ("\r\n--%s--\r\n" % edge).encode()
    request = urllib.request.Request(
        "https://api.telegram.org/bot%s/%s" % (t["token"], method), data=body,
        headers={"Content-Type": "multipart/form-data; boundary=" + edge})
    try:
        with urllib.request.urlopen(request, timeout=90) as answer:
            return json.loads(answer.read().decode()).get("ok", False)
    except (OSError, ValueError):
        return False


def alert(name, cam, picture, tell):
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    text = "ক্যামেরা '%s': %s সময়ে নড়াচড়া দেখা গেছে।" % (name, stamp)
    if cam.get("look"):
        match, description = seen(picture, cam["look"])
        if not match:
            return False
        text = "ক্যামেরা '%s': %s\n%s\n%s" % (name, stamp, "খোঁজা হচ্ছিল: " + cam["look"], description)
    video = picture.with_suffix(".mp4")
    has_video = clip(cam["url"], video)
    sent = send_file(picture, text)
    if has_video:
        send_file(video, text)
    where = "" if sent else "\nছবি: %s%s" % (picture, "\nভিডিও: %s" % video if has_video else "")
    tell(text + where)
    return True


def prune():
    files = sorted(folder().glob("*.*"), key=lambda p: p.stat().st_mtime)
    for path in files[:-KEEP]:
        path.unlink()


def watch_one(name, tell, rounds=None, every=EVERY):
    last, last_alert, failures, count = b"", 0.0, 0, 0
    now = folder() / ("now_%s.jpg" % name)
    while rounds is None or count < rounds:
        count += 1
        cam = load().get(name)
        if not cam or not cam.get("on"):
            return
        if now.exists():
            now.unlink()
        if not snapshot(cam["url"], now):
            failures += 1
            if failures == 3:
                tell("ক্যামেরা '%s' থেকে ছবি আসছে না। বিদ্যুৎ, WiFi বা ঠিকানা দেখুন।" % name)
        else:
            failures = 0
            frame = small(now)
            if moved(last, frame, cam.get("sens", 4)) and time.time() - last_alert > COOLDOWN:
                keep = folder() / ("%s_%s.jpg" % (name, time.strftime("%Y%m%d_%H%M%S")))
                shutil.copy(str(now), str(keep))
                if alert(name, cam, keep, tell):
                    last_alert = time.time()
                prune()
            last = frame
        time.sleep(every)


def serve():
    from . import reminders
    running = {}
    while True:
        for name, cam in load().items():
            if cam.get("on") and not (running.get(name) and running[name].is_alive()):
                running[name] = threading.Thread(target=watch_one, args=(name, reminders.deliver), daemon=True)
                running[name].start()
        time.sleep(10)


def command(args):
    """cam add|list|remove|on|off|look|sens|snap ... -> reply"""
    data = load()
    word = args[0].lower() if args else "list"
    if word == "list":
        rows = ["%s: %s%s" % (n, "চালু" if c.get("on") else "বন্ধ",
                              ", খোঁজে: " + c["look"] if c.get("look") else "") for n, c in data.items()]
        return "\n".join(rows) or "কোনো ক্যামেরা নেই। লিখুন: cam add গেট rtsp://ইউজার:পাসওয়ার্ড@ঠিকানা/stream"
    if word == "add":
        if len(args) != 3 or not NAME.match(args[1]) or not URL.match(args[2]):
            return "লিখুন: cam add নাম ঠিকানা  (নামে ফাঁকা থাকবে না, যেমন বাড়ি-গেট)"
        if not shutil.which("ffmpeg"):
            return "আগে Termux-এ চালান: pkg install -y ffmpeg"
        data[args[1]] = {"url": args[2], "on": True, "look": "", "sens": 4}
        save(data)
        return ("'%s' যোগ হলো। প্রথমবার হলে AVA রিস্টার্ট দিন (restart)। ঠিকানায় পাসওয়ার্ড থাকলে "
                "মেসেজটা মুছে দিন।" % args[1])
    name = args[1] if len(args) > 1 else ""
    if name not in data:
        return "এই নামে ক্যামেরা নেই। cam list দেখুন।"
    if word == "remove":
        del data[name]
    elif word in ("on", "off"):
        data[name]["on"] = word == "on"
    elif word == "look":
        data[name]["look"] = " ".join(args[2:])[:200]
    elif word == "sens" and len(args) == 3 and args[2].isdigit() and 1 <= int(args[2]) <= 50:
        data[name]["sens"] = int(args[2])
    elif word == "snap":
        picture = folder() / ("snap_%s_%d.jpg" % (name, time.time()))
        if not snapshot(data[name]["url"], picture):
            return "ছবি তোলা গেল না। ঠিকানা আর সংযোগ দেখুন।"
        sent = send_file(picture, "ক্যামেরা '%s' %s" % (name, time.strftime("%H:%M:%S")))
        return "ছবি Telegram-এ পাঠালাম।" if sent else "ছবি রাখা হয়েছে: %s" % picture
    else:
        return "cam list | add | remove | on | off | look | sens | snap"
    save(data)
    return "ঠিক আছে।"


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a == ["serve"]:
        serve()
    else:
        print(command(a))
    return 0


if __name__ == "__main__":
    sys.exit(main())
