from .. import discord_api as D

NAME = "discord"
DESCRIPTION = (
    'Read and write Discord channels in the servers AVA\'s bot has joined (setup: ava-discord setup). '
    'args: {"action": "channels"|"read"|"send", "channel": "#name or id", "text": "...", "limit": 10}. '
    'channels = list all channels; read = last messages of a channel; '
    'send = post a message (the owner is asked first).'
)


def _s(args, key):
    return str(args.get(key, "")).strip()


def check(args):
    action = _s(args, "action")
    if action in ("channels", "read"):
        return "safe", "reads Discord"
    if action == "send":
        return "ask", "posts a message in a Discord channel"
    return "deny", "unknown discord action"


def summarize(args):
    return "%s %s %s" % (_s(args, "action"), _s(args, "channel"), _s(args, "text")[:200])


def run(args, cwd=None):
    cfg = D.load()
    if not cfg["token"]:
        return "ERROR: Discord is not set up. Tell the user to run: ava-discord setup"
    action = _s(args, "action")
    try:
        chans = D.text_channels(cfg["token"])
        if action == "channels":
            return "\n".join("%s / #%s (%s)" % (c["guild"], c["name"], c["id"]) for c in chans) or "(none)"
        cid = D.resolve(cfg["token"], _s(args, "channel"), chans)
        if action == "read":
            n = max(1, min(int(_s(args, "limit") or 10), 50))
            rows = D.messages(cfg["token"], cid, None, n)
            return "\n".join("%s: %s" % (m["author"].get("username", "?"), m.get("content", "")[:300]) for m in rows) or "(no messages)"
        if action == "send":
            if not _s(args, "text"):
                return "ERROR: text required"
            D.send(cfg["token"], cid, _s(args, "text"))
            return "sent"
        return "ERROR: unknown action"
    except (D.DiscordError, ValueError) as e:
        return "ERROR: %s" % e
