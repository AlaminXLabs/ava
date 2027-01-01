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
                return m["text"].strip().lower() in ("yes", "y", "ha", "হ্যাঁ", "হ্যা", "হা")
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
                        "Hello! I am Padma. Send me a question.\n/clear clears your chat history.")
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
        "content": "You are Padma, a helpful AI chat assistant. Reply in the user's language. Be clear and concise. You have no tools or access to private data. Never claim to perform actions outside this chat."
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
            who = uid if chat_id == uid else "%s@%s" % (uid, chat_id)  # PHASE1
            agent = agents.get(who)
            if agent is None:
                c2 = config.load()
                agent = Agent(
                    c2["openrouter"]["api_key"], c2["openrouter"]["model"],
                    history=_history_for(who), language=c2["language"],
                    on_change=_saver(who), chat_fn=pool.make_chat_fn())
                agent.session = "telegram:%s" % who
                if chat_id != uid:
                    agent.memory_who = "chat-telegram-%s" % chat_id
                agents[who] = agent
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


# LIVE_PROGRESS: show what AVA is doing while it works
import threading

_STATUS = {}
_plain_handle = _handle


def _show(token, chat_id, title):
    st = _STATUS[chat_id]
    body = title + "\n" + "\n".join(st["lines"][-15:])
    try:
        if st["id"] is None:
            sent = tg.call(token, "sendMessage", {"chat_id": chat_id, "text": body}, tries=2)
            st["id"] = sent["message_id"]
        else:
            tg.call(token, "editMessageText", {
                "chat_id": chat_id, "message_id": st["id"], "text": body}, tries=1)
    except tg.TelegramError:
        pass


def _finish_step(st, mark):
    if st["lines"] and st["lines"][-1].startswith("⏳"):
        st["lines"][-1] = mark + st["lines"][-1][1:]


def _event(token, chat_id, msg):
    st = _STATUS.get(chat_id)
    if st is None or not msg.strip() or msg.startswith("    "):
        return
    short = " ".join(msg.split())
    if msg.startswith("->"):
        _finish_step(st, "✅")
        st["lines"].append("⏳ " + short[3:90])
    elif msg.startswith("!! this step failed"):
        _finish_step(st, "❌")
    else:
        st["lines"].append("ℹ️ " + short[:100])
    _show(token, chat_id, "🔧 AVA কাজ করছে...")


def _typing(token, chat_id, stop):
    while not stop.is_set():
        try:
            tg.call(token, "sendChatAction", {"chat_id": chat_id, "action": "typing"},
                    timeout=10, tries=1)
        except tg.TelegramError:
            pass
        stop.wait(4)


def _handle(token, chat_id, text, agent):
    if text.strip().startswith("/"):
        return _plain_handle(token, chat_id, text, agent)
    _STATUS[chat_id] = {"id": None, "lines": []}
    stop = threading.Event()
    threading.Thread(target=_typing, args=(token, chat_id, stop), daemon=True).start()
    title = "⚠️ কাজ থেমে গেছে"
    try:
        _plain_handle(token, chat_id, text, agent)
        title = "📋 কাজের ধাপগুলো"
    finally:
        stop.set()
        st = _STATUS[chat_id]
        if st["lines"]:
            _finish_step(st, "✅" if title.startswith("📋") else "❌")
            _show(token, chat_id, title)
        del _STATUS[chat_id]


# APPROVE_BUTTONS: tap a button instead of typing YES
def _quiet(token, method, params):
    try:
        return tg.call(token, method, params, tries=2)
    except tg.TelegramError:
        return None


def _approver(token, chat_id, uid, state):
    def approver(tool, summary, level, reason):
        tag = "⚠️ বিপজ্জনক! " if level == "danger" else ""
        key = str(time.time_ns())[-12:]
        text = "অনুমতি দরকার। %s%s\n%s: %s" % (tag, reason, tool, summary)
        buttons = {"inline_keyboard": [[
            {"text": "✅ হ্যাঁ", "callback_data": "y" + key},
            {"text": "❌ না", "callback_data": "n" + key}]]}
        if len(text) > 3500:
            tg.send_message(token, chat_id, text[:-3500])
        sent = _quiet(token, "sendMessage", {
            "chat_id": chat_id, "text": text[-3500:], "reply_markup": buttons})
        answer = None
        deadline = time.time() + 120
        while answer is None and time.time() < deadline:
            try:
                ups = tg.get_updates(token, state["offset"], 10)
            except tg.TelegramError:
                time.sleep(2)
                continue
            for u in ups:
                state["offset"] = u["update_id"] + 1
                q = u.get("callback_query")
                m = u.get("message") or {}
                if q and q.get("from", {}).get("id") == uid:
                    _quiet(token, "answerCallbackQuery", {"callback_query_id": q["id"]})
                    if q.get("data") in ("y" + key, "n" + key):
                        answer = q["data"][0] == "y"
                elif m.get("from", {}).get("id") == uid and "text" in m:
                    answer = m["text"].strip().lower() in ("yes", "y", "হ্যাঁ")
                if answer is not None:
                    break
        if sent:
            _quiet(token, "editMessageReplyMarkup", {
                "chat_id": chat_id, "message_id": sent["message_id"],
                "reply_markup": {"inline_keyboard": []}})
        tg.send_message(token, chat_id, "✅ অনুমতি দিয়েছেন" if answer
                        else "❌ বাতিল হয়েছে" if answer is False
                        else "⌛ উত্তর না পাওয়ায় বাতিল")
        return bool(answer)
    from . import grants as _g
    return _g.wrap("telegram", approver)


# CHAT_KEYS: paste an API key in chat and AVA adds it by itself
import re

_KEY_KINDS = (
    ("openrouter", r"sk-or-v1-[A-Za-z0-9]{20,}"),
    ("groq", r"gsk_[A-Za-z0-9]{20,}"),
    ("gemini", r"AIza[A-Za-z0-9_-]{30,}|AQ\.[A-Za-z0-9_-]{30,}"),
    ("cerebras", r"csk-[A-Za-z0-9]{20,}"),
    ("nvidia", r"nvapi-[A-Za-z0-9_-]{20,}"),
    ("xai", r"xai-[A-Za-z0-9]{20,}"),
)
_OTHER_SECRET = (r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|\d{8,11}:[A-Za-z0-9_-]{35}"
                 r"|sk-[A-Za-z0-9_-]{20,}")
_IDS = {}
_real_updates = tg.get_updates


def _noting_updates(*args, **kwargs):
    ups = _real_updates(*args, **kwargs)
    for u in ups:
        m = u.get("message") or {}
        if "text" in m and "chat" in m:
            _IDS[(m["chat"]["id"], m["text"])] = m.get("message_id")
    return ups


tg.get_updates = _noting_updates


def _find_key(text):
    """-> (provider, key). provider is "" for a secret we cannot place. None if no secret."""
    for name, pattern in _KEY_KINDS:
        m = re.search(pattern, text)
        if m:
            return name, m.group(0)
    named = [n for n in pool.PRESETS if n != "custom" and re.search(
        r"(?<![A-Za-z])%s(?![A-Za-z])" % n, text, re.I)]
    if named and "://" not in text:
        for word in re.findall(r"[A-Za-z0-9_-]{30,}", text):
            if re.search(r"\d", word) and re.search(r"[A-Za-z]", word):
                return named[0], word
    m = re.search(_OTHER_SECRET, text)
    return ("", m.group(0)) if m else None


_before_keys = _handle


def _handle(token, chat_id, text, agent):
    message_id = _IDS.pop((chat_id, text), None)
    found = None if text.strip().startswith("/") else _find_key(text)
    if found is None:
        return _before_keys(token, chat_id, text, agent)
    name, key = found
    deleted = False
    if message_id:
        try:
            tg.call(token, "deleteMessage", {"chat_id": chat_id, "message_id": message_id})
            deleted = True
        except tg.TelegramError:
            pass
    if name:
        from .provider_cmd import addkey_from_text
        tg.send_message(token, chat_id, "🔑 %s কী পেয়েছি, যাচাই করছি..." % name)
        reply = addkey_from_text("/addkey %s %s" % (name, key))
    else:
        reply = ("এটা গোপন কী মনে হচ্ছে, কিন্তু কোন সার্ভিসের তা বুঝিনি, তাই যোগ করিনি। "
                 "AI কী হলে সার্ভিসের নামসহ আবার দিন, যেমন: mistral <কী>")
    if not deleted:
        reply += "\nআপনার কী-ওয়ালা মেসেজটা নিজে মুছে দিন।"
    tg.send_message(token, chat_id, reply)


# ALLOW_TASK: one button approves everything for the current task; notes are kept
_ALL = set()
_RISKY = re.compile(r"\b(rm|rmdir|unlink|delete\w*|remove\w*|drop)\b|--force|--hard|মুছ", re.I)


def _approver(token, chat_id, uid, state):
    def approver(tool, summary, level, reason):
        if chat_id in _ALL and not _RISKY.search("%s %s" % (tool, summary)):
            return True
        tag = "⚠️ বিপজ্জনক! " if level == "danger" else ""
        key = str(time.time_ns())[-12:]
        text = "অনুমতি দরকার। %s%s\n%s: %s" % (tag, reason, tool, summary)
        buttons = {"inline_keyboard": [
            [{"text": "✅ হ্যাঁ", "callback_data": "y" + key},
             {"text": "❌ না", "callback_data": "n" + key}],
            [{"text": "✅✅ এই কাজের সব অনুমতি", "callback_data": "a" + key}]]}
        if len(text) > 3500:
            tg.send_message(token, chat_id, text[:-3500])
        sent = _quiet(token, "sendMessage", {
            "chat_id": chat_id, "text": text[-3500:], "reply_markup": buttons})
        answer = None
        deadline = time.time() + 120
        while answer is None and time.time() < deadline:
            try:
                ups = tg.get_updates(token, state["offset"], 10)
            except tg.TelegramError:
                time.sleep(2)
                continue
            for u in ups:
                state["offset"] = u["update_id"] + 1
                q = u.get("callback_query")
                m = u.get("message") or {}
                if q and q.get("from", {}).get("id") == uid:
                    _quiet(token, "answerCallbackQuery", {"callback_query_id": q["id"]})
                    data = q.get("data", "")
                    if data[1:] == key:
                        answer = data[0]
                elif m.get("from", {}).get("id") == uid and "text" in m:
                    word = m["text"].strip().lower()
                    answer = ("a" if word in ("সব", "all") else
                              "y" if word in ("yes", "y", "হ্যাঁ") else "n")
                if answer is not None:
                    break
        if sent:
            _quiet(token, "editMessageReplyMarkup", {
                "chat_id": chat_id, "message_id": sent["message_id"],
                "reply_markup": {"inline_keyboard": []}})
        if answer == "a":
            _ALL.add(chat_id)
        tg.send_message(token, chat_id, {
            "y": "✅ অনুমতি দিয়েছেন", "a": "✅✅ এই কাজে আর জিজ্ঞেস করব না",
            "n": "❌ বাতিল হয়েছে"}.get(answer, "⌛ উত্তর না পাওয়ায় বাতিল"))
        return answer in ("y", "a")
    from . import grants as _g
    return _g.wrap("telegram", approver)


def _note(text):
    try:
        path = config.HOME / "my_notes.txt"
        config.HOME.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M"), " ".join(text.split())))
        os.chmod(path, 0o600)
    except OSError:
        pass


_before_notes = _handle


def _handle(token, chat_id, text, agent):
    _ALL.discard(chat_id)
    if not text.startswith("/") and _find_key(text) is None:
        _note(text)
    try:
        return _before_notes(token, chat_id, text, agent)
    finally:
        _ALL.discard(chat_id)


# SOURCE_RISKY: "allow all" never covers code changes
_RISKY = re.compile(_RISKY.pattern + r"|AVA SOURCE", re.I)


# WHATSAPP_CHAT: "whatsapp <number>" links WhatsApp from the Telegram chat
_before_wa = _handle


def _handle(token, chat_id, text, agent):
    m = re.match(r"^\s*whatsapp\s+(?:add\s+)?\+?(\d{10,15})\s*$", text, re.I)
    if not m:
        return _before_wa(token, chat_id, text, agent)
    number = m.group(1)
    if len(number) == 11 and number.startswith("01"):
        number = "88" + number
    cfg = config.load()
    cfg["whatsapp"] = {"owner": number, "allowed": [number]}
    config.save(cfg)
    stamp = config.HOME / "whatsapp" / "last_pair"
    if stamp.exists():
        stamp.unlink()
    tg.send_message(token, chat_id, "ঠিক আছে, ১ মিনিটের মধ্যে এখানে WhatsApp কোড পাঠাব।")


# WA_CLOUD: add official WhatsApp Cloud API details from the Telegram chat
import urllib.error
import urllib.request

_WA_FILE = config.HOME / "whatsapp" / "cloud.json"
_WA_NAMES = {"token": "Access token", "id": "Phone number ID", "secret": "App Secret"}
_WA_RULES = {"token": r"EAA[A-Za-z0-9]{50,}", "id": r"\d{10,20}", "secret": r"[0-9a-f]{32}"}


def _wa_load():
    try:
        return json.loads(_WA_FILE.read_text())
    except (OSError, ValueError):
        return {}


def _wa_save(data):
    _WA_FILE.parent.mkdir(parents=True, exist_ok=True)
    _WA_FILE.write_text(json.dumps(data))
    os.chmod(_WA_FILE, 0o600)


def _wa_verify(data):
    req = urllib.request.Request(
        "https://graph.facebook.com/v23.0/%s" % data["id"],
        headers={"Authorization": "Bearer " + data["token"]})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            number = json.loads(r.read().decode()).get("display_phone_number", "?")
        return "✅ যাচাই হয়েছে। AVA-র WhatsApp নম্বর: %s" % number
    except urllib.error.HTTPError as e:
        return "❌ Meta মানেনি (HTTP %s)। টোকেন বা ID আবার দিন।" % e.code
    except (OSError, ValueError):
        return "❌ Meta-র সাথে যোগাযোগ হয়নি। পরে 'wa status' লিখুন।"


def _wa_status():
    data = _wa_load()
    lines = ["%s %s" % ("✅" if data.get(k) else "⬜", v) for k, v in _WA_NAMES.items()]
    if data.get("token") and data.get("id"):
        lines.append(_wa_verify(data))
    return "\n".join(lines)


_before_cloud = _handle


def _handle(token, chat_id, text, agent):
    t = text.strip()
    cmd = re.match(r"(?is)^(?:wa|whatsapp)\s+(token|id|secret|status)\b\s*:?\s*(.*)$", t)
    if cmd:
        kind, value = cmd.group(1).lower(), cmd.group(2).strip()
    elif re.fullmatch(_WA_RULES["token"], t):
        kind, value = "token", t
    elif re.fullmatch(_WA_RULES["secret"], t):
        kind, value = "secret", t
    else:
        return _before_cloud(token, chat_id, text, agent)
    message_id = _IDS.pop((chat_id, text), None)
    if kind == "status":
        tg.send_message(token, chat_id, _wa_status())
        return
    note = ""
    if kind != "id":
        try:
            tg.call(token, "deleteMessage", {"chat_id": chat_id, "message_id": message_id})
        except tg.TelegramError:
            note = "\nআপনার মেসেজটা নিজে মুছে দিন।"
    if not re.fullmatch(_WA_RULES[kind], value):
        tg.send_message(token, chat_id,
                        "%s ঠিক মনে হচ্ছে না, আবার কপি করে দিন।%s" % (_WA_NAMES[kind], note))
        return
    data = _wa_load()
    data[kind] = value
    _wa_save(data)
    tg.send_message(token, chat_id, "সেভ হয়েছে।%s\n%s" % (note, _wa_status()))


# WA_OWNER: whose WhatsApp number may command AVA
_before_owner = _handle


def _handle(token, chat_id, text, agent):
    m = re.match(r"(?i)^\s*wa\s+(owner|account)\s+\+?(\d{10,20})\s*$", text)
    if not m:
        return _before_owner(token, chat_id, text, agent)
    kind, value = m.group(1).lower(), m.group(2)
    if kind == "owner" and len(value) == 11 and value.startswith("01"):
        value = "88" + value
    data = _wa_load()
    data[kind] = value
    _wa_save(data)
    tg.send_message(token, chat_id, "সেভ হয়েছে ✅")


# GMAIL_FORM: connect Gmail by answering two questions in the chat
_FORM = {}
_RISKY = re.compile(_RISKY.pattern + r"|send email", re.I)


def _gmail_connect(address, password):
    import contextlib
    import io
    from . import email_config
    old = email_config.load()
    data = dict(email_config.PROVIDERS["gmail"], provider="gmail",
                address=address, password=password)
    email_config.save(data)
    with contextlib.redirect_stdout(io.StringIO()):
        failed = email_config.test_connection()
    if not failed:
        return True
    if old:
        email_config.save(old)
    else:
        email_config.EMAIL_FILE.unlink()
    return False


_before_gmail = _handle


def _handle(token, chat_id, text, agent):
    t = text.strip()

    def say(message):
        tg.send_message(token, chat_id, message)

    if re.fullmatch(r"(?i)(gmail|জিমেইল)(\s+(add|যোগ|যোগ করো|অ্যাড করো))?", t):
        _FORM[chat_id] = {}
        return say("📝 ধাপ ১/২: আপনার Gmail ঠিকানা লিখুন।\n(বন্ধ করতে: বাতিল)")
    form = _FORM.get(chat_id)
    if form is None:
        return _before_gmail(token, chat_id, text, agent)
    if t.lower() in ("বাতিল", "cancel", "/cancel"):
        del _FORM[chat_id]
        return say("বাতিল করা হলো।")
    if "address" not in form:
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", t):
            return say("ঠিকানাটা ঠিক নয়। আবার লিখুন, অথবা লিখুন: বাতিল")
        form["address"] = t
        return say("📝 ধাপ ২/২: ১৬ অক্ষরের App Password দিন (আসল পাসওয়ার্ড নয়)।\n"
                   "বানাতে: myaccount.google.com/apppasswords (আগে 2-Step Verification চালু থাকতে হবে)")
    try:
        tg.call(token, "deleteMessage",
                {"chat_id": chat_id, "message_id": _IDS.pop((chat_id, text), None)})
    except tg.TelegramError:
        say("আপনার পাসওয়ার্ডের মেসেজটা নিজে মুছে দিন।")
    password = "".join(t.split())
    if not re.fullmatch(r"[A-Za-z]{16}", password):
        return say("এটা App Password নয় (১৬টা অক্ষর হয়)। আবার দিন, অথবা লিখুন: বাতিল")
    say("যাচাই করছি...")
    if _gmail_connect(form["address"], password):
        del _FORM[chat_id]
        return say("✅ Gmail যুক্ত হয়েছে। এখন বলতে পারেন: শেষ ৫টা মেইল দেখাও")
    say("❌ Gmail লগইন হয়নি। App Password আবার দিন, অথবা লিখুন: বাতিল")


# GITHUB_AND_MEMORY: add a GitHub token from chat; remember a longer conversation
_RealAgent = Agent


def Agent(*args, **kwargs):
    kwargs.setdefault("max_history", 100)
    return _RealAgent(*args, **kwargs)


_before_github = _handle


def _handle(token, chat_id, text, agent):
    m = re.search(r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}", text)
    if not m:
        return _before_github(token, chat_id, text, agent)
    try:
        tg.call(token, "deleteMessage",
                {"chat_id": chat_id, "message_id": _IDS.pop((chat_id, text), None)})
        note = ""
    except tg.TelegramError:
        note = "\nটোকেনের মেসেজটা নিজে মুছে দিন।"
    from .tools import github as tool
    try:
        user = tool.gh.whoami(m.group(0))
    except Exception:
        return tg.send_message(token, chat_id, "❌ টোকেনটা GitHub মানেনি।" + note)
    cfg = config.load()
    cfg["github"]["token"] = m.group(0)
    config.save(cfg)
    name = user.get("login", "") if isinstance(user, dict) else str(user)
    tg.send_message(token, chat_id, "✅ GitHub যুক্ত হয়েছে: %s%s" % (name, note))


# SKILL_CHAT: approve what AVA learned, from the chat
_before_skills = _handle


def _handle(token, chat_id, text, agent):
    from . import skill_learning as sl
    t = text.strip()

    def say(message):
        tg.send_message(token, chat_id, message)

    waiting = sl.pending_names()
    m = re.fullmatch(r"(?i)(রাখো|approve|বাদ|reject)(\s+(\S+))?", t)
    if m and waiting:
        name = m.group(3) or waiting[-1]
        if name in waiting:
            keep = m.group(1).lower() in ("রাখো", "approve")
            ok, why = (sl.approve if keep else sl.reject)(name)
            if ok:
                agent.set_language(agent.language)
                return say(("✅ skill রাখা হলো: " if keep else "🗑️ বাদ দেওয়া হলো: ") + name)
            return say("❌ হয়নি: " + why)
    if t.lower() in ("skills pending", "শেখা"):
        return say("অপেক্ষায় আছে:\n" + "\n".join(waiting) if waiting else "অপেক্ষায় কিছু নেই।")
    result = _before_skills(token, chat_id, text, agent)
    for name in sl.pending_names():
        if name not in waiting:
            body = sl._read_pending(name) or ""
            say("🧠 নতুন কিছু শিখেছি:\n\n%s\n\nরাখতে লিখুন: রাখো %s\nবাদ দিতে: বাদ %s"
                % (body[:2500], name, name))
    return result


# STORAGE_BOT: "storage <bot token>" sets the second bot that keeps knowledge
_before_storage = _handle


def _handle(token, chat_id, text, agent):
    m = re.match(r"(?i)^\s*storage\s+(\d{8,11}:[A-Za-z0-9_-]{35})\s*$", text)
    if not m:
        return _before_storage(token, chat_id, text, agent)
    from . import knowledge
    try:
        tg.call(token, "deleteMessage",
                {"chat_id": chat_id, "message_id": _IDS.pop((chat_id, text), None)})
    except tg.TelegramError:
        tg.send_message(token, chat_id, "টোকেনের মেসেজটা নিজে মুছে দিন।")
    other = m.group(1)
    if other == token:
        return tg.send_message(token, chat_id, "❌ এটা চ্যাট বটের টোকেন। দ্বিতীয় বটেরটা দিন।")
    try:
        tg.send_message(other, chat_id, "✅ AVA-র জ্ঞান এখানে জমা হবে।")
    except tg.TelegramError:
        return tg.send_message(token, chat_id,
                               "❌ আগে দ্বিতীয় বট খুলে Start চাপুন, তারপর আবার পাঠান।")
    knowledge.set_bot(other, chat_id)
    tg.send_message(token, chat_id, "✅ স্টোরেজ বট যুক্ত হয়েছে।")


# COLLECT_CHAT: control the collector from the chat
_before_collect = _handle


def _handle(token, chat_id, text, agent):
    m = re.match(r"(?i)^\s*collect\s+(on|off|status|add)\b\s*(.*)$", text)
    if not m:
        return _before_collect(token, chat_id, text, agent)
    from . import collector
    word, rest = m.group(1).lower(), m.group(2).strip()
    data = collector.state()
    if word == "add" and rest:
        data["extra"] = (data["extra"] + [rest[:100]])[-30:]
    elif word in ("on", "off"):
        data["on"] = word == "on"
    collector.save_state(data)
    tg.send_message(token, chat_id, "সংগ্রহ: %s\nআজ: %d/%d, মোট: %d পাতা\nআপনার বিষয়: %s" % (
        "চালু ✅" if data["on"] else "বন্ধ ⏸️", data["count"], collector.DAILY,
        data["total"], ", ".join(data["extra"]) or "নেই"))


# SPEED_CHAT: "collect every 60" and "translate on/off"
_before_speed = _handle


def _handle(token, chat_id, text, agent):
    m = re.match(r"(?i)^\s*(?:collect\s+every\s+(\d+)|translate\s+(on|off))\s*$", text)
    if not m:
        return _before_speed(token, chat_id, text, agent)
    from . import collector
    data = collector.state()
    if m.group(1):
        data["every"] = max(collector.MIN_EVERY, int(m.group(1)))
        reply = "✅ প্রতি %d সেকেন্ডে সংগ্রহ করব।" % data["every"]
    else:
        data["translate"] = m.group(2).lower() == "on"
        reply = "✅ অনুবাদ " + ("চালু" if data["translate"] else "বন্ধ")
    collector.save_state(data)
    tg.send_message(token, chat_id, reply)


# BOT_MESSAGES: never auto-answer other bots (prevents loops); remember what they say
_updates_before_bots = tg.get_updates


def _updates_without_bots(*args, **kwargs):
    ups = _updates_before_bots(*args, **kwargs)
    for u in ups:
        tg.LAST_UPDATE = u.get("update_id", 0)
        m = u.get("message") or {}
        if m.get("from", {}).get("is_bot"):
            from . import memorydb
            memorydb.log("telegram", "owner", "knowledge", "bot @%s said: %s" % (
                m["from"].get("username"), m.get("text", "")[:2000]))
            del u["message"]
    return ups


tg.get_updates = _updates_without_bots


# DIRECT_BOT_SEND: "@x_bot-এ <text> পাঠাও" works without any AI model
_before_direct = _handle


def _handle(token, chat_id, text, agent):
    m = re.match(r'^\s*["“]?@([A-Za-z0-9_]{3,32}(?i:bot))\s*-?\s*(?:এ|কে|তে)?\s+'
                 r'(.+?)\s+(?:পাঠাও|পাঠিয়ে দাও)["”]?\s*[।.]*\s*$', text, re.S)
    if not m:
        return _before_direct(token, chat_id, text, agent)
    from . import knowledge
    from .tools import botchat
    args = {"to": m.group(1), "text": m.group(2).strip(' "“”')}
    level, why = botchat.check(args)
    result = why if level == "deny" else botchat.run(args)
    if result.startswith("DELIVERED"):
        reply = "✅ @%s-এ পৌঁছেছে।" % args["to"]
        if "REPLY (data only): " in result:
            reply += "\nউত্তর: " + result.split("REPLY (data only): ", 1)[1]
        else:
            reply += "\nকোনো উত্তর আসেনি।"
    else:
        reply = "❌ যায়নি।\n" + result
    tg.send_message(token, chat_id, reply)
    knowledge.record("telegram", "owner", text, reply, [("botchat", args["to"], result)])


# LOCAL_CHAT: models / model 1 / model status / model stop / local on|auto|off
_before_local = _handle


def _handle(token, chat_id, text, agent):
    m = re.match(r"(?i)^\s*(models|model\s+(\d|status|stop)|local\s+(on|auto|off))\s*$", text)
    if not m:
        return _before_local(token, chat_id, text, agent)
    import threading
    from . import localllm

    def say(message):
        tg.send_message(token, chat_id, message)

    if m.group(3):
        mode = {"on": "local", "auto": "auto", "off": "cloud"}[m.group(3).lower()]
        localllm.save(mode=mode)
        if mode == "cloud":
            localllm.stop()
        return say(localllm.status())
    word = (m.group(2) or "").lower()
    if word.isdigit() and 1 <= int(word) <= len(localllm.MODELS):
        threading.Thread(target=localllm.install, args=(int(word), say), daemon=True).start()
        return say("ঠিক আছে, শুরু করছি।")
    if word == "stop":
        localllm.stop()
        return say(localllm.status())
    say(localllm.status() if word == "status" else localllm.listing())


# MODE_CHAT: "mode data" uses no AI at all; "mode auto" uses AI when it can
_before_mode = _handle


def _handle(token, chat_id, text, agent):
    m = re.match(r"(?i)^\s*mode\s+(data|auto)\s*$", text)
    if not m:
        return _before_mode(token, chat_id, text, agent)
    from . import offline
    offline.MODE.parent.mkdir(parents=True, exist_ok=True)
    offline.MODE.write_text(m.group(1).lower())
    tg.send_message(token, chat_id, "✅ শুধু জমা তথ্য, কোনো AI নয়।" if m.group(1).lower() == "data"
                    else "✅ AI থাকলে AI, না থাকলে জমা তথ্য।")


# BOT_REGISTRY: bot add|list|remove, and discuss [data] bot1 bot2: topic
_before_registry = _handle


def _handle(token, chat_id, text, agent):
    t = text.strip()
    add = re.match(r"(?is)^bot\s+add\s+([A-Za-z0-9_]{2,20})\s+(\d{8,11}:[A-Za-z0-9_-]{35})\s*(.*)$", t)
    other = re.match(r"(?i)^bot\s+(list|remove)\s*([A-Za-z0-9_]*)$", t)
    talk = re.match(r"(?is)^discuss\s+(data\s+)?([A-Za-z0-9_ ]+?)\s*:\s*(.+)$", t)
    if not (add or other or talk):
        return _before_registry(token, chat_id, text, agent)
    from . import botagents

    def say(message):
        tg.send_message(token, chat_id, message)

    known = botagents.bots()
    if add:
        try:
            tg.call(token, "deleteMessage",
                    {"chat_id": chat_id, "message_id": _IDS.pop((chat_id, text), None)})
        except tg.TelegramError:
            say("টোকেনের মেসেজটা নিজে মুছে দিন।")
        name, new_token = add.group(1).lower(), add.group(2)
        if new_token == token:
            return say("❌ এটা মেইন বটের টোকেন, অন্য বট দিন।")
        try:
            user = tg.call(new_token, "getMe", tries=2).get("username")
        except tg.TelegramError:
            return say("❌ টোকেন কাজ করছে না।")
        known[name] = {"token": new_token, "username": user, "role": add.group(3)[:200]}
        botagents.save_bots(known)
        return say("✅ %s (@%s) যোগ হয়েছে। বটটা খুলে Start চাপুন।" % (name, user))
    if other:
        name = other.group(2).lower()
        if other.group(1).lower() == "remove" and known.pop(name, None):
            botagents.save_bots(known)
        return say("\n".join("• %s (@%s) %s" % (n, i.get("username"), i.get("role", ""))
                             for n, i in known.items()) or "কোনো বট যোগ করা নেই।")
    names = talk.group(2).lower().split()
    missing = [n for n in names if n not in known]
    if missing or len(names) < 2:
        return say("অন্তত ২টা যোগ করা বটের নাম দিন। পাইনি: %s" % ", ".join(missing))
    say("💬 আলোচনা শুরু (%s)" % ("শুধু বটের ডাটা" if talk.group(1) else "AI মডেলসহ"))
    botagents.discuss(names, talk.group(3)[:500], bool(talk.group(1)), say)


# PUBLISH_CHAT: "publish" shows the changed files, "publish yes" uploads them
_before_publish = _handle


def _handle(token, chat_id, text, agent):
    m = re.match(r"(?i)^\s*(publish|পাবলিশ করো|পাবলিশ)(\s+yes)?\s*$", text)
    if not m:
        return _before_publish(token, chat_id, text, agent)
    from . import push_changes as publish
    tg.send_message(token, chat_id, "আপলোড করছি..." if m.group(2) else "বদল খুঁজছি, টেস্ট চালাচ্ছি...")
    try:
        reply = publish.push() if m.group(2) else publish.plan()
    except Exception as e:
        reply = "❌ হয়নি: %s" % type(e).__name__
    tg.send_message(token, chat_id, reply)


# TEAM_CHAT: team <job> | team deep <job> | team stop | dashboard
_before_team = _handle


class _Board(object):
    """Sends messages, and keeps one status message edited live."""

    def __init__(self, token, chat_id):
        self.token, self.chat_id, self.id, self.at = token, chat_id, None, 0

    def __call__(self, message):
        tg.send_message(self.token, self.chat_id, message)

    def update(self, body):
        if self.id and time.time() - self.at < 2 and "ধাপ: শেষ" not in body:
            return
        self.at = time.time()
        try:
            if self.id is None:
                self.id = tg.call(self.token, "sendMessage",
                                  {"chat_id": self.chat_id, "text": body})["message_id"]
            else:
                tg.call(self.token, "editMessageText", {
                    "chat_id": self.chat_id, "message_id": self.id, "text": body}, tries=1)
        except tg.TelegramError:
            pass


def _handle(token, chat_id, text, agent):
    m = re.match(r"(?is)^\s*(?:team\s+(deep\s+)?(.+)|dashboard|ড্যাশবোর্ড)\s*$", text)
    if not m:
        return _before_team(token, chat_id, text, agent)
    import threading
    from . import team
    board = _Board(token, chat_id)
    goal = (m.group(2) or "").strip()
    if not goal:
        return board(team.dashboard())
    if goal.lower() == "stop":
        team.STOP.set()
        return board("থামাচ্ছি...")
    threading.Thread(target=team.run, args=(goal[:2000], board, bool(m.group(1))),
                     daemon=True).start()


# MENU_BUTTONS
import sys as _sys
from . import tgmenu as _tgmenu
_tgmenu.attach(_sys.modules[__name__])


# TG_PLUS
import sys as _sys
from . import tgplus as _tgplus
_tgplus.attach(_sys.modules[__name__])


# TG_CONNECT
import sys as _sys
from . import tgconnect as _tgconnect
_tgconnect.attach(_sys.modules[__name__])


# WA_RISKY: "allow all" never covers deleting WhatsApp data or GitHub uploads
_RISKY = re.compile(_RISKY.pattern + r"|wa_contact_remove|wa_session_logout|wa_account_disconnect|github_vault", re.I)


# FILE_INPUT
import sys as _sys
from . import fileinput as _fileinput
_fileinput.attach_telegram(_sys.modules[__name__])


# OWNER_COMMANDS
import sys as _sys
from . import ownercmd as _ownercmd
_ownercmd.attach(_sys.modules[__name__])


# SMART_FEEDBACK: /good and /bad from the owner
_before_rating = _handle


def _handle(token, chat_id, text, agent):
    word = (text.strip().split() or [""])[0].split("@")[0].lower()
    ids = (config.load().get("telegram") or {}).get("allowed_user_ids") or []
    if word in ("/good", "/bad") and ids and int(ids[0]) == chat_id:
        from .intelligence import feedback
        return tg.send_message(token, chat_id, feedback.rate(word == "/good"))
    return _before_rating(token, chat_id, text, agent)
