"""AVA's tool for the user's X account."""
from .. import xapi

NAME = "xaccount"
TOOLSET = "planning"
DESCRIPTION = (
    'The user\'s X (Twitter) account. args: {"action": "me" | "posts" | "post" | "delete", '
    '"text": "...", "id": "..."}. Posting and deleting need approval and cost money. '
    "You cannot create X accounts."
)


def check(args):
    action = str(args.get("action", ""))
    if action in ("me", "posts"):
        return "safe", "reads the user's own X account"
    if action == "post" and str(args.get("text", "")).strip():
        return "danger", "publishes a public post on X"
    if action == "delete" and str(args.get("id", "")).isdigit():
        return "danger", "deletes a post on X"
    return "deny", "use me, posts, post (with text) or delete (with id)"


def summarize(args):
    action = str(args.get("action", ""))
    if action in ("post", "delete"):
        return "X PUBLIC %s: %s" % (action.upper(), args.get("text") or args.get("id"))
    return "x " + action


def run(args, cwd=None):
    try:
        action = args.get("action")
        if action == "post":
            return xapi.post(str(args["text"]))
        if action == "delete":
            return xapi.delete(args.get("id"))
        return xapi.posts() if action == "posts" else xapi.me()
    except (OSError, ValueError, KeyError) as e:
        return "ERROR: %s" % e
