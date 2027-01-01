"""The owner's calendar."""
from .. import reminders

NAME = "calendar"
TOOLSET = "planning"
DESCRIPTION = ('Calendar and current date. args: {"action": "today|month|list|add|remove", "month": '
               '"YYYY-MM", "date": "YYYY-MM-DD", "time": "HH:MM", "title": "text", "id": "for remove"}. '
               "An event with a time also reminds the owner then.")


def check(args):
    action = str(args.get("action", "today"))
    if action in ("today", "month", "list", "add"):
        return "safe", "owner's calendar"
    if action == "remove":
        return "ask", "removes a calendar event"
    return "deny", "unknown calendar action"


def summarize(args):
    return " ".join(str(args.get(k, "")) for k in ("action", "date", "time", "title", "id")).strip()


def run(args, cwd=None):
    action = str(args.get("action", "today"))
    try:
        if action == "today":
            today = reminders.datetime.now().strftime("%Y-%m-%d")
            return reminders.now_text() + "\n" + reminders.event_text(today)
        if action == "month":
            return reminders.month_text(str(args.get("month", "")))
        if action == "list":
            return reminders.event_text()
        if action == "add":
            return reminders.add_event(args.get("date", ""), args.get("title", ""), args.get("time", ""))
        return reminders.remove_event(args.get("id", ""))
    except ValueError as e:
        return "ERROR: %s" % e
