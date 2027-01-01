"""AVA notices new update files and new small models, tells you, and installs when you say.

An update is a file named AVA_..._Update.zip in your Download folder.

    python -m ava.updates                 show updates and their size
    python -m ava.updates install         install the new ones
    python -m ava.updates auto on|off     install by itself (read the warning)
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from .cronlib import HOME

STATE = HOME / "updates.json"
FOLDERS = ("/sdcard/Download", "~/storage/downloads")
NAME = re.compile(r"^AVA_[A-Za-z0-9_]+_Update(?: ?\(\d+\))?\.zip$")
MAX_BYTES = 20 * 1024 * 1024
WARNING = ("সাবধান: এটা চালু থাকলে Download ফোল্ডারে AVA_..._Update.zip নামে যা আসবে, AVA নিজেই "
           "চালাবে। অচেনা কারো পাঠানো এমন ফাইল ডাউনলোড করবেন না।")


def load():
    try:
        data = json.loads(STATE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(STATE) + ".tmp"
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, str(STATE))


def digest(path):
    with open(str(path), "rb") as f:
        return hashlib.sha256(f.read(MAX_BYTES + 1)).hexdigest()


def found():
    """-> [(path, size, hash)], oldest first, one per content."""
    rows, seen = [], set()
    for folder in FOLDERS:
        base = Path(os.path.expanduser(folder))
        try:
            files = [p for p in base.iterdir() if NAME.match(p.name)]
        except OSError:
            continue
        for p in sorted(files, key=lambda x: x.stat().st_mtime):
            size = p.stat().st_size
            if not 0 < size <= MAX_BYTES:
                continue
            key = digest(p)
            if key not in seen:
                seen.add(key)
                rows.append((p, size, key))
    return rows


def waiting():
    done = load().get("done", {})
    return [r for r in found() if r[2] not in done]


def listing():
    done = load().get("done", {})
    rows = ["%s  %d KB  %s" % (p.name, max(1, size // 1024),
                               done.get(key, "নতুন, ইনস্টল হয়নি")) for p, size, key in found()]
    return "\n".join(rows) or "Download ফোল্ডারে কোনো আপডেট ফাইল নেই।"


def install_one(path):
    """-> (True/False, last lines of the installer)"""
    with tempfile.TemporaryDirectory() as folder:
        try:
            with zipfile.ZipFile(str(path)) as z:
                names = z.namelist()
                if any(n.startswith("/") or ".." in n.split("/") for n in names) or \
                        sum(i.file_size for i in z.infolist()) > 4 * MAX_BYTES:
                    return False, "zip ফাইলটা নিরাপদ নয়"
                tops = {n.split("/")[0] for n in names}
                top = tops.pop() if len(tops) == 1 else ""
                if top + "/install.py" not in names or not any(n.startswith(top + "/payload/") for n in names):
                    return False, "এটা AVA আপডেটের গঠন নয়"
                z.extractall(folder)
            done = subprocess.run([sys.executable, "install.py"], cwd=os.path.join(folder, top),
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=900)
        except (OSError, zipfile.BadZipFile, subprocess.TimeoutExpired) as e:
            return False, str(e)[:300]
        out = done.stdout.decode("utf-8", "replace").strip()
        return done.returncode == 0 and "INSTALL OK" in out, out[-600:]


def install_all():
    rows = waiting()
    if not rows:
        return "নতুন কোনো আপডেট নেই।", 0
    lines, good = [], 0
    for path, _, key in rows:
        ok, out = install_one(path)
        data = load()
        data.setdefault("done", {})[key] = "ইনস্টল হয়েছে" if ok else "ব্যর্থ"
        save(data)
        good += ok
        lines.append("%s: %s" % (path.name, "ইনস্টল হয়েছে" if ok else "ব্যর্থ\n" + out))
    return "\n".join(lines), good


def restart_later():
    """Restart AVA in a few seconds so the new code is used."""
    script = HOME / "restart.sh"
    script.parent.mkdir(parents=True, exist_ok=True)
    (HOME / "logs").mkdir(parents=True, exist_ok=True)
    script.write_text("sleep 8\npkill -f ava-run\npkill -f 'ava.runall'\npkill -f ' -m ava'\nsleep 3\n"
                      "cd \"$HOME/ava\" && PYTHONPATH=\"$HOME/ava\" nohup '%s' -m ava.runall "
                      ">> \"$HOME/.ava/logs/boot.log\" 2>&1 &\n" % sys.executable)
    subprocess.Popen(["sh", str(script)], start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def new_models(fetch=None):
    """New small models since the last look. The first look only remembers."""
    from . import modelstore
    rows = (fetch or modelstore.fetch)(out=lambda *a: None)
    if not rows:
        return []
    data = load()
    known = set(data.get("models", []))
    fresh = [r for r in rows if r[0] not in known] if known else []
    data["models"] = sorted(known | {r[0] for r in rows})[-4000:]
    data["models_at"] = time.time()
    save(data)
    return sorted(fresh, key=lambda r: -r[2])[:5]


def tick(tell, fetch=None):
    """One look for news. Called every few minutes while AVA runs."""
    data = load()
    told = set(data.get("told", []))
    fresh = [r for r in waiting() if r[2] not in told]
    if fresh:
        data["told"] = sorted(told | {r[2] for r in fresh})
        save(data)
        rows = "\n".join("%s (%d KB)" % (p.name, max(1, s // 1024)) for p, s, _ in fresh)
        if data.get("auto"):
            tell("নতুন আপডেট পেয়েছি, ইনস্টল করছি:\n" + rows)
            report, good = install_all()
            tell(report + ("\n\nAVA রিস্টার্ট হচ্ছে।" if good else ""))
            if good:
                restart_later()
        else:
            tell("নতুন আপডেট এসেছে:\n%s\n\nইনস্টল করতে লিখুন: আপডেট ইনস্টল করো" % rows)
    if time.time() - load().get("models_at", 0) > 7 * 86400:
        models = new_models(fetch)
        if models:
            tell("নতুন ছোট মডেল এসেছে (সাইজ আনুমানিক, পরীক্ষা করা নয়):\n" +
                 "\n".join("~%d MB  %s" % (r[1], r[0]) for r in models) +
                 "\n\nনিতে হলে Termux-এ: python -m ava.modelstore")


def watch():
    from . import reminders
    while True:
        try:
            tick(reminders.deliver)
        except Exception as e:      # the watcher must stay alive
            print("update check failed: %s: %s" % (type(e).__name__, e), flush=True)
        time.sleep(300)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if not a:
        print(listing())
        print("\nনিজে থেকে ইনস্টল:", "চালু" if load().get("auto") else "বন্ধ")
    elif a == ["watch"]:
        watch()
    elif a == ["install"]:
        report, good = install_all()
        print(report)
        if good:
            print("নতুন কোড চালু করতে AVA রিস্টার্ট হচ্ছে।")
            restart_later()
    elif a in (["auto", "on"], ["auto", "off"]):
        data = load()
        data["auto"] = a[1] == "on"
        if data["auto"]:
            data["told"] = []
            print(WARNING)
        save(data)
        print("OK")
    else:
        print(__doc__)
        return 1
    return 0


# KEEP_RESTART: after an update AVA comes back with its keeper
def restart_later():
    script = HOME / "restart.sh"
    (HOME / "logs").mkdir(parents=True, exist_ok=True)
    script.write_text("sleep 8\npkill -f ava-run\npkill -f 'ava.runall'\npkill -f ' -m ava'\nsleep 3\n"
                      "cd \"$HOME/ava\" && PYTHONPATH=\"$HOME/ava\" nohup '%s' -m ava.keeper "
                      ">> \"$HOME/.ava/logs/boot.log\" 2>&1 &\n" % sys.executable)
    subprocess.Popen(["sh", str(script)], start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# RELEASE: GitHub updates, and never offer what is already installed
_waiting_before_release = waiting
_tick_before_release = tick


def waiting():
    from . import release
    rows = []
    for row in _waiting_before_release():
        v = release.zip_version(row[0])
        if not v or release.newer(v):
            rows.append(row)
    return rows


def tick(tell, fetch=None):
    from . import release
    _tick_before_release(tell, fetch)
    release.check(sys.modules[__name__], tell)


if __name__ == "__main__":
    sys.exit(main())
