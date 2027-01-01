"""AVA updates."""
from .. import updates

NAME = "updates"
TOOLSET = "planning"
DESCRIPTION = 'AVA\'s own update files. args: {"action": "list|install"}. Install needs the owner\'s yes.'


def check(args):
    action = str(args.get("action", "list"))
    if action == "list":
        return "safe", "lists update files"
    if action == "install":
        return "danger", "installs new code into AVA"
    return "deny", "unknown updates action"


def summarize(args):
    if str(args.get("action")) == "install":
        return "install: " + ", ".join("%s (%d KB)" % (p.name, max(1, s // 1024)) for p, s, _ in updates.waiting())
    return "list updates"


def run(args, cwd=None):
    if str(args.get("action", "list")) != "install":
        return updates.listing()
    report, good = updates.install_all()
    if good:
        updates.restart_later()
        report += "\nAVA কয়েক সেকেন্ড পরে রিস্টার্ট হবে।"
    return report
