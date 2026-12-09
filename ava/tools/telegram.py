import json

from .. import config
from ..providers import telegram as tg

NAME = "telegram"
DESCRIPTION = (
    'Send Telegram messages through AVA\'s bot. '
    'args: {"action": "chats"|"send", "chat_id": "123456", "text": "..."}. '
    'chats = list people who have started the bot (only they can receive messages); '
    'send = send the text exactly as given (the owner is asked first).'
)
HIST = config.HOME / "telegram_history.json"


def _s(args, key):
    return str(args.get(key, "")).strip()


def known_chats(cfg):
    ids = [str(i) for i in cfg.get("telegram", {}).get("allowed_user_ids", [])]
    try:
        ids += [str(k) for k in json.loads(HIST.read_text()).keys()]
    except (OSError, ValueError, AttributeError):
        pass
    return sorted(set(ids))


def check(args):
    action = _s(args, "action")
    if action == "chats":
        return "safe", "lists Telegram chats that started the bot"
    if action == "send":
        return "ask", "sends a Telegram message"
    return "deny", "unknown telegram action"


def summarize(args):
    return "send to %s: %s" % (_s(args, "chat_id"), _s(args, "text")[:200])


def run(args, cwd=None):
    cfg = config.load()
    token = cfg.get("telegram", {}).get("token", "")
    if not token:
        return "ERROR: Telegram is not set up. Tell the user to run: ava telegram setup"
    action = _s(args, "action")
    if action == "chats":
        return "\n".join(known_chats(cfg)) or "(nobody has started the bot yet)"
    if action != "send":
        return "ERROR: unknown action"
    chat_id, text = _s(args, "chat_id"), str(args.get("text", ""))
    if not text.strip():
        return "ERROR: text required"
    try:
        cid = int(chat_id)
    except ValueError:
        return "ERROR: chat_id must be a number; use action chats to see who can receive messages"
    try:
        for i in range(0, len(text), 4000):
            tg.send_message(token, cid, text[i:i + 4000])
    except tg.TelegramError as e:
        why = str(e).replace(token, "***")[:200]
        hint = "" if str(cid) in known_chats(cfg) else " (this person has not started the bot; Telegram only lets a bot message people who pressed Start)"
        return "ERROR: Telegram refused: %s%s" % (why, hint)
    return "sent to %s" % cid
