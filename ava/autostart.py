"""ava-autostart: make AVA start by itself after a reboot (Linux, macOS, Windows, Termux). ava-update: get the newest AVA."""
import getpass
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = "https://github.com/AlaminXLabs/ava.git"
PY = sys.executable
LINUX_UNIT = Path.home() / ".config" / "systemd" / "user" / "ava.service"
MAC_PLIST = Path.home() / "Library" / "LaunchAgents" / "com.alaminxlabs.ava.plist"
TERMUX_BOOT = Path.home() / ".termux" / "boot" / "ava-start.sh"
WIN_BAT = Path.home() / ".ava" / "ava-start.bat"


def kind():
    if os.environ.get("TERMUX_VERSION") or "com.termux" in os.environ.get("PREFIX", ""):
        return "termux"
    if sys.platform.startswith("linux"):
        return "linux"
    if sys.platform == "darwin":
        return "macos"
    if sys.platform.startswith("win"):
        return "windows"
    return "unknown"


def files_for(k):
    """{path: (content, executable)} that make AVA start by itself on this kind of system."""
    if k == "linux":
        return {LINUX_UNIT: ("[Unit]\nDescription=AVA agent (AlaminXLabs)\nAfter=network-online.target\n"
                             "Wants=network-online.target\n\n[Service]\nExecStart=%s -m ava.runall\n"
                             "Restart=always\nRestartSec=10\n\n[Install]\nWantedBy=default.target\n" % PY, False)}
    if k == "macos":
        return {MAC_PLIST: ('<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict>\n'
                            '<key>Label</key><string>com.alaminxlabs.ava</string>\n<key>ProgramArguments</key>'
                            '<array><string>%s</string><string>-m</string><string>ava.runall</string></array>\n'
                            '<key>RunAtLoad</key><true/>\n<key>KeepAlive</key><true/>\n</dict></plist>\n' % PY, False)}
    if k == "termux":
        return {TERMUX_BOOT: ("#!/data/data/com.termux/files/usr/bin/sh\ntermux-wake-lock\nsleep 40\n"
                              "%s -m ava.runall >> %s/.ava/logs/boot.log 2>&1\n" % (PY, Path.home()), True)}
    if k == "windows":
        return {WIN_BAT: ('@echo off\r\n:loop\r\n"%s" -m ava.runall\r\ntimeout /t 15 /nobreak >nul\r\ngoto loop\r\n' % PY, False)}
    return {}


def _run(cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        return p.returncode == 0, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def enable(k=None, dry=False):
    k = k or kind()
    if k == "unknown":
        return ["This system is not supported for auto start."]
    out = []
    for path, (content, exe) in files_for(k).items():
        out.append("write %s" % path)
        if not dry:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            if exe:
                path.chmod(0o755)
    (Path.home() / ".ava" / "logs").mkdir(parents=True, exist_ok=True) if not dry else None
    steps = {
        "linux": [["systemctl", "--user", "daemon-reload"], ["systemctl", "--user", "enable", "--now", "ava"],
                  ["loginctl", "enable-linger", getpass.getuser()]],
        "macos": [["launchctl", "load", "-w", str(MAC_PLIST)]],
        "windows": [["schtasks", "/create", "/tn", "AVA Agent", "/tr", str(WIN_BAT), "/sc", "onlogon", "/f"]],
    }.get(k, [])
    for cmd in steps:
        if dry:
            out.append("run: " + " ".join(cmd))
            continue
        if not shutil.which(cmd[0]):
            out.append("not found: %s (skipped)" % cmd[0])
            continue
        ok, msg = _run(cmd)
        out.append("%s: %s%s" % (" ".join(cmd[:3]), "ok" if ok else "FAILED", "" if ok else " - " + msg[:150]))
    if k == "termux":
        out.append("Now install the Termux:Boot app (same source as Termux), open it once, and allow Termux "
                   "to run in the background (battery: unrestricted).")
    return out


def disable(k=None):
    k = k or kind()
    out = []
    cmds = {"linux": [["systemctl", "--user", "disable", "--now", "ava"]],
            "macos": [["launchctl", "unload", "-w", str(MAC_PLIST)]],
            "windows": [["schtasks", "/delete", "/tn", "AVA Agent", "/f"]]}.get(k, [])
    for cmd in cmds:
        if shutil.which(cmd[0]):
            ok, msg = _run(cmd)
            out.append("%s: %s" % (" ".join(cmd[:3]), "ok" if ok else "FAILED " + msg[:100]))
    for path in files_for(k):
        if path.exists():
            path.unlink()
            out.append("removed %s" % path)
    return out or ["nothing to remove"]


def status(k=None):
    k = k or kind()
    rows = ["system: %s" % k]
    for path in files_for(k):
        rows.append("%s: %s" % (path, "present" if path.exists() else "missing"))
    if k == "linux" and shutil.which("systemctl"):
        rows.append("service: " + _run(["systemctl", "--user", "is-active", "ava"])[1])
    return rows


def update():
    """Install the newest AVA from GitHub, keeping your settings."""
    ok, msg = _run([PY, "-m", "pip", "install", "--upgrade", "git+" + REPO])
    return ["updated to the newest version. Restart ava-run to use it." if ok else "update FAILED: " + msg[-300:]]


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    dry = "--dry-run" in a
    a = [x for x in a if x != "--dry-run"]
    cmd = a[0] if a else ""
    if cmd == "enable":
        rows = enable(dry=dry)
    elif cmd == "disable":
        rows = disable()
    elif cmd == "status":
        rows = status()
    else:
        print("ava-autostart enable | disable | status   (add --dry-run to only show what would happen)")
        return 1
    print("\n".join(rows))
    return 0


def update_main(argv=None):
    print("\n".join(update()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
