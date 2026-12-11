import getpass
import json
import os
import time

from . import config
from .core.agent import Agent
from .providers import openrouter as orr
from .providers import pool
from .providers import telegram as tg

HIST_FILE = config.HOME / "telegram_history.json"


def _load_all():
    try:
        data = json.loads(HIST_FILE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _history_for(uid):
    h = _load_all().get(str(uid), [])
    return [m for m in h if isinstance(m, dict) and "role" in m and "content" in m]


def _saver(uid):
    def save(history):
        data = _load_all()
        data[str(uid)] = history[-200:]
        config.HOME.mkdir(parents=True, exist_ok=True)
        tmp = HIST_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False))
        os.chmod(tmp, 0o600)
        tmp.replace(HIST_FILE)
    return save


def _setup():
    cfg = config.load()
    t = cfg["telegram"]
    print("In Telegram open @BotFather, send /newbot, follow the steps, copy the token.")
    token = ""
    me = {}
    for _ in range(3):
        tok = getpass.getpass("Bot token (hidden, paste then press Enter): ").strip().strip("\"'")
        if not tok:
            print("Nothing pasted, try again.")
            continue
        try:
            me = tg.call(tok, "getMe")
        except tg.TelegramError as e:
            print("Token rejected:", e)
            continue
        token = tok
        break
    if not token:
        print("Setup stopped. Run again: ava telegram setup")
        return 1
    bot = me.get("username", "")
    print("Bot found: @%s" % bot)
    try:
        tg.call(token, "deleteWebhook")
        pending = tg.get_updates(token, 0, 0)
    except tg.TelegramError as e:
        print("Telegram error:", e)
        return 1
    offset = pending[-1]["update_id"] + 1 if pending else 0
    print("Now open Telegram and send any message to @%s" % bot)
    print("(waiting up to 2 minutes)...")
    deadline = time.time() + 120
    while time.time() < deadline:
        try:
            ups = tg.get_updates(token, offset, 10)
        except tg.TelegramError as e:
            print("Telegram error:", e)
            time.sleep(3)
            continue
        for u in ups:
            offset = u["update_id"] + 1
            m = u.get("message")
            if not m or "from" not in m:
                continue
            f = m["from"]
            name = ("%s %s" % (f.get("first_name", ""), f.get("last_name", ""))).strip()
            print("Message from: %s (@%s) id=%s" % (name, f.get("username", "-"), f["id"]))
            ans = input("Allow ONLY this account to control the agent? [y/N]: ")
            if ans.strip().lower() != "y":
                print("Not allowed. Setup stopped.")
                return 1
            t["token"] = token
            t["allowed_user_ids"] = [f["id"]]
            config.save(cfg)
            try:
                tg.get_updates(token, offset, 0)
                tg.send_message(token, m["chat"]["id"],
                                "AVA connected. Send me a task. /clear resets memory.")
            except tg.TelegramError:
                pass
            from . import grants as _g
            _g.setup_prompt("telegram")
            print("Saved. Start the bot with: ava telegram run")
            return 0
    print("No message received. Run again: ava telegram setup")
    return 1


def _approver(token, chat_id, uid, state):
    def approver(tool, summary, level, reason):
        tag = "DANGEROUS! " if level == "danger" else ""
        tg.send_message(token, chat_id,
                        "Approval needed. %s%s\n%s: %s\nReply YES to run. Anything else cancels (waits 2 min)."
                        % (tag, reason, tool, summary))
        deadline = time.time() + 120
        while time.time() < deadline:
            try:
                ups = tg.get_updates(token, state["offset"], 10)
            except tg.TelegramError:
                time.sleep(2)
                continue
            for u in ups:
                state["offset"] = u["update_id"] + 1
                m = u.get("message") or {}
                if m.get("from", {}).get("id") != uid or "text" not in m:
                    continue
                return m["text"].strip().lower() in ("yes", "y")
        tg.send_message(token, chat_id, "No reply, cancelled.")
        return False
    from . import grants as _g
    return _g.wrap("telegram", approver)


def _event(token, chat_id, msg):
    if msg.startswith("->"):
        try:
            tg.send_message(token, chat_id, "[tool] " + msg[3:300])
        except tg.TelegramError:
            pass


def _handle(token, chat_id, text, agent):
    t = text.strip()
    if t in ("/start", "/help"):
        tg.send_message(token, chat_id,
                        "AVA ready. Send a task or question.\n"
                        "/clear reset memory\n/lang bn|en reply language\n/model show model")
        return
    if t == "/clear":
        agent.clear()
        tg.send_message(token, chat_id, "Memory cleared.")
        return
    if t == "/model":
        tg.send_message(token, chat_id, agent.model)
        return
    if t.startswith("/lang"):
        parts = t.split()
        if len(parts) == 2 and parts[1] in ("bn", "en"):
            cfg = config.load()
            cfg["language"] = parts[1]
            config.save(cfg)
            agent.set_language(parts[1])
            tg.send_message(token, chat_id, "Language set to " + parts[1])
        else:
            tg.send_message(token, chat_id, "Use: /lang bn  or  /lang en")
        return
    try:
        tg.call(token, "sendChatAction", {"chat_id": chat_id, "action": "typing"})
    except tg.TelegramError:
        pass
    try:
        reply = agent.say(text)
    except orr.ProviderError as e:
        reply = "Provider error: %s" % e
    tg.send_message(token, chat_id, reply)



def _public_handle(token, chat_id, uid, text):
    """Safe public chat: AI conversation only, no agent tools."""
    msg = text.strip()
    if msg in ("/start", "/help"):
        tg.send_message(token, chat_id,
                        "Hello! I am AVA. Send me a question.\n/clear clears your chat history.")
        return
    if msg == "/clear":
        _saver(uid)([])
        tg.send_message(token, chat_id, "Your chat history was cleared.")
        return
    if msg.startswith("/"):
        tg.send_message(token, chat_id, "Available commands: /start, /help, /clear")
        return
    if len(msg) > 2000:
        tg.send_message(token, chat_id, "Please keep messages under 2000 characters.")
        return

    history = _history_for(uid)[-20:]
    cfg = config.load()
    messages = [{
        "role": "system",
        "content": "You are AVA, a helpful AI chat assistant. Reply in the user's language. Be clear and concise. You have no tools or access to private data. Never claim to perform actions outside this chat."
    }]
    messages.extend(history)
    messages.append({"role": "user", "content": msg})

    try:
        tg.call(token, "sendChatAction", {"chat_id": chat_id, "action": "typing"})
    except tg.TelegramError:
        pass

    answer = pool.make_chat_fn()(messages)
    history.extend([
        {"role": "user", "content": msg},
        {"role": "assistant", "content": str(answer)}
    ])
    _saver(uid)(history[-40:])
    tg.send_message(token, chat_id, str(answer))

def _run():
    cfg = config.load()
    t = cfg["telegram"]
    o = cfg["openrouter"]
    if not t["token"] or not t["allowed_user_ids"]:
        print("Run first: ava telegram setup")
        return 1
    if not pool.providers(cfg):
        print("Run first: ava setup  (or: ava provider add)")
        return 1
    token = t["token"]
    allowed = set(int(i) for i in t["allowed_user_ids"])
    try:
        me = tg.call(token, "getMe")
        tg.call(token, "deleteWebhook")
    except tg.TelegramError as e:
        print("Telegram error:", e)
        return 1
    print("Bot @%s running. Allowed ids: %s. Stop: Ctrl+C" % (
        me.get("username"), sorted(allowed)))
    state = {"offset": 0}
    agents = {}
    while True:
        try:
            ups = tg.get_updates(token, state["offset"], 30)
        except tg.TelegramError as e:
            print("poll error:", e)
            time.sleep(5)
            continue
        except KeyboardInterrupt:
            print("\nStopped.")
            return 0
        for u in ups:
            state["offset"] = u["update_id"] + 1
            m = u.get("message")
            if not m or "text" not in m:
                continue
            sender = m.get("from", {})
            uid = sender.get("id")
            chat = m.get("chat", {})
            chat_id = chat.get("id")
            if not uid or not chat_id or sender.get("is_bot"):
                continue
            if uid not in allowed:
                if chat.get("type") != "private":
                    continue
                try:
                    _public_handle(token, chat_id, uid, m["text"])
                except orr.ProviderError as e:
                    try:
                        tg.send_message(token, chat_id, "AI provider error: %s" % str(e)[:250])
                    except tg.TelegramError:
                        pass
                except Exception as e:
                    print("public chat error:", type(e).__name__)
                    try:
                        tg.send_message(token, chat_id, "Sorry, AVA could not answer this message.")
                    except tg.TelegramError:
                        pass
                continue
            if m["text"].strip().startswith("/addkey"):
                _addkey_cmd(token, chat_id, m)
                continue
            agent = agents.get(uid)
            if agent is None:
                c2 = config.load()
                agent = Agent(
                    c2["openrouter"]["api_key"], c2["openrouter"]["model"],
                    history=_history_for(uid), language=c2["language"],
                    on_change=_saver(uid), chat_fn=pool.make_chat_fn())
                agents[uid] = agent
            agent.approver = _approver(token, chat_id, uid, state)
            agent.on_event = lambda msg, c=chat_id: _event(token, c, msg)
            try:
                _handle(token, chat_id, m["text"], agent)
            except KeyboardInterrupt:
                print("\nStopped.")
                return 0
            except Exception as e:
                print("handler error:", type(e).__name__)
                try:
                    tg.send_message(token, chat_id, "Error: %s" % type(e).__name__)
                except tg.TelegramError:
                    pass


def cmd_telegram(args):
    sub = args[0] if args else ""
    if sub == "setup":
        return _setup()
    if sub == "run":
        return _run()
    if sub == "remove":
        cfg = config.load()
        cfg["telegram"]["token"] = ""
        cfg["telegram"]["allowed_user_ids"] = []
        config.save(cfg)
        print("Telegram removed.")
        return 0
    print("Use: ava telegram setup | run | remove")
    return 0 if not sub else 1


def _addkey_cmd(token, chat_id, m):
    from .provider_cmd import addkey_from_text
    reply = addkey_from_text(m["text"])
    try:
        tg.call(token, "deleteMessage",
                {"chat_id": chat_id, "message_id": m["message_id"]})
    except tg.TelegramError:
        reply += "\n(I could not delete your message. Please delete it yourself.)"
    tg.send_message(token, chat_id, reply)
