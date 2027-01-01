"""ava-cron: run and manage AVA's scheduled jobs."""
import subprocess
import sys

from . import cronlib

HELP = """ava-cron              run the scheduler (keep this session open)
ava-cron list         show jobs
ava-cron add NAME "WHEN" KIND "TEXT"   (KIND: notify | shell | ask)
ava-cron remove NAME
Example: ava-cron add medicine "daily 05:20" notify "Take medicine"
"""


def _notify(text):
    try:
        subprocess.run(["termux-notification", "--title", "AVA", "--content", text],
                       timeout=20, capture_output=True)
        return "notified: " + text
    except (OSError, subprocess.TimeoutExpired):
        return "REMINDER: " + text


def _ask(text):
    try:
        p = subprocess.run([sys.executable, "-m", "ava", "ask", text],
                           capture_output=True, text=True, timeout=600,
                           stdin=subprocess.DEVNULL)
        return ((p.stdout or "") + (p.stderr or "")).strip()[-500:] or "(no output)"
    except subprocess.TimeoutExpired:
        return "ERROR: timed out after 600s"


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    cmd = args[0] if args else "run"
    try:
        if cmd == "run":
            cronlib.loop({"notify": _notify, "ask": _ask})
        elif cmd == "list":
            for j in cronlib.list_jobs():
                print("%s [%s] %s | %s | next=%s%s" % (
                    j["name"], j["kind"], j["spec"], j["payload"][:50], j["next"],
                    "" if j["enabled"] else " (paused)"))
        elif cmd == "add" and len(args) == 5:
            print("scheduled id=%s first run %s" % cronlib.add_job(
                args[1], args[2], args[3], args[4]))
        elif cmd == "remove" and len(args) == 2:
            print("removed", cronlib.remove_job(args[1]))
        else:
            print(HELP)
            return 1
    except ValueError as e:
        print("Error:", e)
        return 1
    except KeyboardInterrupt:
        print("\nScheduler stopped.")
    return 0


# CRON_TO_CHAT: scheduled results reach the owner's chats, not only the Termux log
from . import reminders as _reminders
_notify, _ask = _reminders.notify, _reminders.ask


if __name__ == "__main__":
    sys.exit(main())
