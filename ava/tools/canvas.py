"""Show a page on the phone screen."""
import re
import shutil
import subprocess
from pathlib import Path

NAME = "canvas"
TOOLSET = "file"
DESCRIPTION = ('Make an HTML page (chart, table, report) and open it on the phone. '
               'args: {"name": "report", "html": "<full html>"}')


def check(args):
    return "ask", "writes a page and opens it in the browser"


def summarize(args):
    return "page " + str(args.get("name", "page"))


def run(args, cwd=None):
    html = str(args.get("html", ""))
    if not html.strip() or len(html) > 500000:
        return "ERROR: html is empty or too large"
    name = re.sub(r"[^\w-]", "_", str(args.get("name") or "page"))[:40]
    try:
        folder = Path.home() / "share" / "canvas"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (name + ".html")
        if "charset" not in html.lower():
            html = '<meta charset="utf-8">' + html
        path.write_text(html, encoding="utf-8")
        if shutil.which("termux-open"):
            subprocess.call(["termux-open", str(path)], timeout=10)
            return "saved and opened: %s" % path
        return "saved: %s" % path
    except (OSError, subprocess.SubprocessError) as e:
        return "ERROR: %s" % e
