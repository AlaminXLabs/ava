"""Lets the user say in their own words what AVA should collect."""
NAME = "learn"
TOOLSET = "planning"
DESCRIPTION = (
    "Collect and study a website link or a topic name in the background. "
    'args: {"target": "<https link or topic>", "count": <pages, use 2000 for all>}. '
    "Use it when the user asks to fetch, copy or learn information from somewhere."
)


def check(args):
    if str(args.get("target", "")).strip():
        return "safe", "collects public pages"
    return "deny", "target required"


def summarize(args):
    return "learn %s x%s" % (str(args.get("target", ""))[:100], args.get("count", 50))


def run(args, cwd=None):
    from .. import collector, knowledge
    if not knowledge.bot():
        return "ERROR: the storage bot is not set up yet"
    try:
        count = int(args.get("count") or 50)
    except ValueError:
        count = 2000
    collector.request(str(args["target"]).strip(), count)
    return "Queued. Collection runs in the background; the user gets a message when done."
