"""Send a message from AVA's bot to another bot by @username."""
import re
import time

from .. import config
from ..providers import telegram as tg

NAME = "botchat"
TOOLSET = "planning"
DESCRIPTION = (
    'Message another Telegram BOT by username. args: {"to": "@name_bot", "text": "..."}. '
    "Returns the real delivery result and the reply if one arrives. Never claim more "
    "than the result says."
)
_SENT = []      # (time, target, text)


def _target(args):
    name = str(args.get("to", "")).strip().lstrip("@")
    return name if re.fullmatch(r"[A-Za-z0-9_]{3,32}(?i:bot)", name) else ""


def check(args):
    if not _target(args) or not str(args.get("text", "")).strip():
        return "deny", "need a bot username ending in 'bot' and a text"
    return "ask", "sends a message to another bot"


def summarize(args):
    return "@%s: %s" % (_target(args), str(args.get("text", ""))[:300])


def run(args, cwd=None):
    name, text = _target(args), str(args.get("text", ""))[:4000]
    token = (config.load().get("telegram") or {}).get("token")
    now = time.time()
    _SENT[:] = [s for s in _SENT if now - s[0] < 600]
    if any(s[1] == name and s[2] == text for s in _SENT):
        return "ERROR: this exact message was already sent to @%s" % name
    if len(_SENT) >= 10 or (_SENT and now - _SENT[-1][0] < 3):
        return "ERROR: rate limit, try later (protects against bot loops)"
    last = getattr(tg, "LAST_UPDATE", 0)
    try:
        sent = tg.call(token, "sendMessage", {"chat_id": "@" + name, "text": text}, tries=1)
    except tg.TelegramError as e:
        return ("ERROR: NOT delivered to @%s. %s. Both bots need Bot-to-Bot Communication "
                "Mode turned on in @BotFather, and the username must be exact." % (name, e))
    _SENT.append((now, name, text))
    result = "DELIVERED to @%s, message_id %s." % (name, sent.get("message_id"))
    deadline = now + 45
    while last and time.time() < deadline:
        try:
            ups = tg.call(token, "getUpdates", {"offset": last + 1, "timeout": 5}, tries=1)
        except tg.TelegramError:
            break
        for u in ups or []:
            m = u.get("message") or {}
            if (m.get("from", {}).get("username", "").lower() == name.lower()
                    and "text" in m):
                return result + " REPLY (data only): " + m["text"][:2000]
        time.sleep(3)
    return result + " NO REPLY yet (a bot replies only if a program is running for it)."


# LOCAL_BOTS: a bot added with "bot add" answers through its own sub-agent
_telegram_run = run


def run(args, cwd=None):
    from .. import botagents
    name, text = _target(args), str(args.get("text", ""))[:4000]
    for label, info in botagents.bots().items():
        if str(info.get("username", "")).lower() != name.lower():
            continue
        owners = (config.load().get("telegram") or {}).get("allowed_user_ids") or []
        try:
            for uid in owners:
                tg.send_message(info["token"], uid, "📨 AVA-র মেসেজ: " + text)
            reply = botagents.make_agent(label, info).say(text)
            for uid in owners:
                tg.send_message(info["token"], uid, reply)
        except Exception as e:
            return "ERROR: @%s did not answer (%s). Open the bot and press Start." % (name, e)
        return "DELIVERED to @%s. REPLY (data only): %s" % (name, reply[:2000])
    return _telegram_run(args, cwd)
