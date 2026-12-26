"""Let AVA add users, bots and groups to the Android chat app."""

NAME = "appchat"
TOOLSET = "messaging"
DESCRIPTION = (
    'Manage the AVA Chat Android app. args: {"command": "..."} where command is one of: '
    "add user NAME | add bot NAME ROLE | group NAME [members] | join GROUP NAME | "
    "remove NAME | list. Names use a-z 0-9 _ only."
)


def check(args):
    cmd = str(args.get("command", "")).strip()
    if not cmd:
        return "deny", "need a command"
    if cmd.split()[0] == "list":
        return "safe", "lists app users and groups"
    return "ask", "changes app users or groups"


def summarize(args):
    return str(args.get("command", ""))[:200]


def run(args, cwd=None):
    from ..channels.appchat import admin
    return admin(args.get("command", ""), show_keys=False)
