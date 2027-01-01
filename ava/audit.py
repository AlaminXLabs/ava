"""Read-only audit of the AVA that is really on this phone.

Run:  cd ~/ava && python -m ava.audit      (report: ~/ava_audit.txt, no keys in it)
"""
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

from . import config, tools
from .cronlib import HOME
from .providers import pool

ROOT = Path(__file__).resolve().parent
OTHER = re.compile("her" + "mes|open" + "claw", re.I)


def main():
    files = [p for p in ROOT.rglob("*.py")]
    text = {p: p.read_text(errors="replace") for p in files}
    old = [p for p in ROOT.rglob("*") if re.search(r"\.bak|\.before|backup", p.name)]
    lines = ["Python %s on %s" % (platform.python_version(), platform.machine()),
             "Source files: %d, lines: %d, old copies: %d" % (len(files), sum(t.count("\n") for t in text.values()), len(old)),
             "Tools: %d (small tools inside: %d)" % (len(tools.REGISTRY), sum(
                 len(getattr(m, "TOOLS", None) or {}) for m in tools.REGISTRY.values()))]
    for name in ("telegram_bot.py", "core/agent.py", "runall.py", "whatsapp_bot.py"):
        body = text.get(ROOT / name, "")
        lines.append("Layers stacked in %s: %d" % (name, len(re.findall(r"^# [A-Z][A-Z0-9_]{3,}", body, re.M))))
    lines.append("Files naming other agents: %s" % (", ".join(sorted(
        str(p.relative_to(ROOT)) for p, t in text.items() if OTHER.search(t))) or "none"))
    open_files = [str(p.relative_to(HOME)) for p in HOME.glob("*.json") if p.stat().st_mode & 0o077]
    lines.append("AVA data files readable by others: %s" % (", ".join(open_files) or "none"))
    lines.append("Providers set up: %s" % (", ".join(str(p.get("name")) for p in pool.providers(config.load())) or "none"))
    lines.append("Packages: node=%s llama-server=%s cloudflared=%s" % tuple(
        "yes" if __import__("shutil").which(x) else "no" for x in ("node", "llama-server", "cloudflared")))
    done = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=str(ROOT.parent),
                          env=dict(os.environ, HOME=str(Path.home() / ".ava_testhome"), PYTHONPATH=str(ROOT.parent)),
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=600)
    lines.append("Tests: " + " | ".join(done.stdout.decode("utf-8", "replace").strip().splitlines()[-3:]))
    report = "\n".join(lines) + "\n"
    (Path.home() / "ava_audit.txt").write_text(report)
    print(report)


if __name__ == "__main__":
    main()
