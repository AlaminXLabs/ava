"""Keeps AVA running: starts it again if it stops.

  python -m ava.keeper          run (use this instead of ava-run)
  python -m ava.keeper check    what is running and the last errors
  python -m ava.keeper boot     start after the phone restarts (needs the Termux:Boot app)
"""
import fcntl
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .cronlib import HOME

TOP = os.path.expanduser("~/ava")


def locked(name):
    """-> an open locked file, or None when another process holds it."""
    HOME.mkdir(parents=True, exist_ok=True)
    handle = open(str(HOME / name), "a")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def wake():
    if shutil.which("termux-wake-lock"):
        subprocess.Popen(["termux-wake-lock"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def keep(rounds=None, pause=10):
    mine = locked("keeper.lock")
    if not mine:
        print("AVA-র পাহারাদার আগে থেকেই চলছে।")
        return 0
    wake()
    env = dict(os.environ, PYTHONPATH=TOP, PYTHONUNBUFFERED="1")
    count = 0
    while rounds is None or count < rounds:
        count += 1
        code = subprocess.run([sys.executable, "-m", "ava.runall"], cwd=TOP, env=env).returncode
        if code == 3:       # another ava-run is active: wait for it to end
            time.sleep(pause * 6)
            continue
        print("AVA থেমে গেছে (%s), %d সেকেন্ড পরে আবার চালু হবে।" % (code, pause), flush=True)
        time.sleep(pause)
    return 0


def check():
    free = locked("runall.lock")
    keeper = locked("keeper.lock")
    out = ["AVA: " + ("বন্ধ" if free else "চলছে"), "পাহারাদার: " + ("বন্ধ" if keeper else "চলছে")]
    for handle in (free, keeper):
        if handle:
            handle.close()
    for name in ("whatsapp", "telegram"):
        try:
            lines = (HOME / "logs" / (name + ".log")).read_text(errors="replace").splitlines()[-400:]
        except OSError:
            continue
        bad = [x for x in lines if any(w in x.lower() for w in ("error", "closed", "traceback", "cannot", "logged out"))]
        out.append("%s লগের শেষ সমস্যা:" % name)
        out += ["  " + x[:150] for x in bad[-5:]] or ["  নেই"]
    return "\n".join(out)


def boot():
    path = Path.home() / ".termux" / "boot" / "ava-start.sh"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/data/data/com.termux/files/usr/bin/sh\ntermux-wake-lock\nsleep 40\n"
                    'cd "$HOME/ava" && PYTHONPATH="$HOME/ava" nohup \'%s\' -m ava.keeper '
                    '>> "$HOME/.ava/logs/boot.log" 2>&1 &\n' % sys.executable)
    os.chmod(str(path), 0o700)
    return "ফোন চালু হলে AVA নিজে চালু হবে। এর জন্য Termux:Boot অ্যাপ বসিয়ে একবার খুলতে হবে।"


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a == ["check"]:
        print(check())
    elif a == ["boot"]:
        print(boot())
    else:
        return keep()
    return 0


if __name__ == "__main__":
    sys.exit(main())
