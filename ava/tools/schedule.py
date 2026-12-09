from .. import cronlib

NAME = "schedule"
DESCRIPTION = (
    'Schedule tasks to run later or repeatedly (the scheduler must be running: ava-cron). '
    'args: {"action": "list"|"add"|"remove"|"pause"|"resume", ...}. '
    'add {name, when, kind, payload}. '
    'when: "every 30m" | "every 2h" | "daily 05:20" | "weekly mon 09:00" | '
    '"once 2026-12-09 08:30" | 5-field cron like "*/15 * * * *". '
    'kind: "notify" (payload = reminder text), "shell" (payload = command), '
    '"ask" (payload = a question or task for AVA). '
    'remove/pause/resume {name}.'
)


def _s(args, key):
    return str(args.get(key, "")).strip()


def check(args):
    action = _s(args, "action")
    if action == "list":
        return "safe", "lists scheduled jobs"
    if action == "add" and _s(args, "kind") == "shell":
        return "danger", "schedules a shell command to run unattended"
    if action in ("add", "remove", "pause", "resume"):
        return "ask", "changes the schedule"
    return "deny", "unknown schedule action"


def summarize(args):
    parts = [_s(args, "action")]
    for k in ("name", "when", "kind", "payload"):
        if _s(args, k):
            parts.append("%s=%s" % (k, _s(args, k)[:120]))
    return " ".join(parts)


def run(args, cwd=None):
    action = _s(args, "action")
    try:
        if action == "list":
            rows = cronlib.list_jobs()
            return "\n".join(
                "%s [%s] %s | %s | next=%s%s" % (
                    j["name"], j["kind"], j["spec"], j["payload"][:60], j["next"],
                    "" if j["enabled"] else " (paused)") for j in rows
            ) or "(no scheduled jobs)"
        if action == "add":
            if not _s(args, "when") or not _s(args, "payload"):
                return "ERROR: when and payload are required"
            jid, nxt = cronlib.add_job(_s(args, "name"), _s(args, "when"),
                                       _s(args, "kind") or "notify", _s(args, "payload"))
            return "scheduled id=%s, first run at %s" % (jid, nxt)
        name = _s(args, "name")
        if not name:
            return "ERROR: name required"
        if action == "remove":
            return "removed %d job(s)" % cronlib.remove_job(name)
        if action in ("pause", "resume"):
            return "updated %d job(s)" % cronlib.set_enabled(name, action == "resume")
        return "ERROR: unknown action"
    except ValueError as e:
        return "ERROR: %s" % e
