"""Timers and daily tasks."""
from .. import cronlib, reminders

NAME = "timer"
TOOLSET = "planning"
DESCRIPTION = ('Timers, alarms and daily tasks; the result is sent to the owner\'s chats. args: '
               '{"action": "set|daily|list|cancel", "minutes": 10, "at": "HH:MM or YYYY-MM-DD HH:MM", '
               '"text": "reminder or task", "numbers": ["also send to these (daily only)"], '
               '"name": "for cancel"}.')


def check(args):
    action = str(args.get("action", "set"))
    if action == "list":
        return "safe", "lists timers"
    if action == "set":
        return "safe", "reminds the owner"
    if action == "daily":
        return "ask", "runs a task every day" + (" and sends it to other people" if args.get("numbers") else "")
    if action == "cancel":
        return "ask", "cancels a timer or job"
    return "deny", "unknown timer action"


def summarize(args):
    return " ".join("%s=%s" % (k, str(v)[:120]) for k, v in args.items())


def run(args, cwd=None):
    action = str(args.get("action", "set"))
    try:
        if action == "list":
            return reminders.jobs_text()
        if action == "set":
            return reminders.add_timer(args.get("text", ""), args.get("minutes"), args.get("at"))
        if action == "daily":
            numbers = args.get("numbers") or []
            numbers = numbers if isinstance(numbers, list) else str(numbers).split(",")
            if not args.get("text"):
                return "ERROR: text (the task) is required"
            return reminders.daily(str(args.get("at", "")), str(args["text"]), numbers)
        return "removed %d" % cronlib.remove_job(str(args.get("name", "")))
    except (ValueError, TypeError) as e:
        return "ERROR: %s" % e
