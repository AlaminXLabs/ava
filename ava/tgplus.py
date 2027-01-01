"""Telegram extras: topics, channels, voice notes, files and user roles."""
import json
import re
import time
import urllib.request
import uuid
from pathlib import Path

from . import config
from .cronlib import HOME

FILE = HOME / "tgplus.json"
INBOX = Path.home() / "share" / "inbox"
ROLES = ("owner", "member", "reader")
THREADS = {}
COMMAND = re.compile(r"(?i)^/?(myid|roles|channels|role\s+(\d+)\s+(owner|member|reader|remove)|"
                     r"channel\s+(add|remove)\s+(-\d+))\s*$")


def data():
    try:
        saved = json.loads(FILE.read_text())
    except (OSError, ValueError):
        saved = {}
    saved.setdefault("roles", {})
    saved.setdefault("channels", [])
    return saved


def store(saved):
    HOME.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(saved))


def allowed():
    return [int(i) for i in (config.load().get("telegram") or {}).get("allowed_user_ids") or []]


def role(uid):
    ids = allowed()
    if ids and uid == ids[0]:
        return "owner"
    return data()["roles"].get(str(uid), "owner" if uid in ids else "reader")


def command(uid, chat_id, text):
    """-> reply for a role or channel command, else None."""
    m = COMMAND.match(text.strip())
    if not m:
        return None
    word = m.group(1).lower()
    if word == "myid":
        return "Your id: %s\nThis chat id: %s" % (uid, chat_id)
    if role(uid) != "owner":
        return "Only the owner can do this."
    saved = data()
    if word == "roles":
        return "\n".join("%d: %s" % (i, role(i)) for i in allowed())
    if word == "channels":
        return "\n".join(str(c) for c in saved["channels"]) or "No channel added."
    if m.group(2):
        target, new = int(m.group(2)), m.group(3).lower()
        if target == allowed()[0]:
            return "The first owner cannot be changed."
        cfg = config.load()
        ids = [int(i) for i in cfg["telegram"]["allowed_user_ids"] if int(i) != target]
        saved["roles"].pop(str(target), None)
        if new != "remove":
            ids.append(target)
            saved["roles"][str(target)] = new
        cfg["telegram"]["allowed_user_ids"] = ids
        config.save(cfg)
        store(saved)
        return "Saved. Restart ava-run to apply."
    channel = int(m.group(5))
    saved["channels"] = [c for c in saved["channels"] if c != channel]
    if m.group(4).lower() == "add":
        saved["channels"].append(channel)
    store(saved)
    return "Saved."


def download(tg, token, file_id):
    info = tg.call(token, "getFile", {"file_id": file_id})
    url = "https://api.telegram.org/file/bot%s/%s" % (token, info["file_path"])
    with urllib.request.urlopen(url, timeout=120) as r:
        body = r.read(20 * 1024 * 1024 + 1)
    if len(body) > 20 * 1024 * 1024:
        raise ValueError("file is larger than 20 MB")
    return body


def transcribe(audio):
    """Speech to text with your Groq or OpenAI key."""
    from .providers import pool
    for p in pool.providers(config.load()):
        base = str(p.get("base_url", "")).rstrip("/")
        model = ("whisper-large-v3" if "api.groq.com" in base else
                 "whisper-1" if "api.openai.com" in base else None)
        if not model:
            continue
        line = uuid.uuid4().hex
        body = ("--%s\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n%s\r\n"
                "--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"voice.ogg\"\r\n"
                "Content-Type: audio/ogg\r\n\r\n" % (line, model, line)).encode()
        body += audio + ("\r\n--%s--\r\n" % line).encode()
        request = urllib.request.Request(base + "/audio/transcriptions", data=body, headers={
            "Authorization": "Bearer " + p["api_key"], "User-Agent": "AVA",
            "Content-Type": "multipart/form-data; boundary=" + line})
        with urllib.request.urlopen(request, timeout=120) as r:
            return json.loads(r.read().decode()).get("text", "").strip()
    raise ValueError("voice needs a Groq or OpenAI key (run: ava setup)")


def prepare(tg, token, update):
    """Turn channel posts, voice notes and files into ordinary text messages."""
    post = update.get("channel_post")
    if post:
        words = str(post.get("text", ""))
        chat = post.get("chat", {}).get("id")
        if words.lower() == "ava myid":
            tg.send_message(token, chat, "This channel id: %s" % chat)
        elif chat in data()["channels"] and words.lower().startswith("ava ") and allowed():
            update["message"] = dict(post, text=words[4:], **{"from": {"id": allowed()[0]}})
    m = update.get("message")
    if not m:
        return
    chat = m.get("chat", {}).get("id")
    if m.get("is_topic_message"):
        THREADS[chat] = m.get("message_thread_id")
    else:
        THREADS.pop(chat, None)
    uid = m.get("from", {}).get("id")
    if "text" in m:
        if m["text"].startswith("/addkey") and role(uid) != "owner":
            m["text"] = "addkey is for the owner only"
        return
    if uid not in allowed() or role(uid) == "reader":
        return
    voice, doc = m.get("voice") or m.get("audio"), m.get("document")
    try:
        if voice:
            m["text"] = transcribe(download(tg, token, voice["file_id"]))
            tg.send_message(token, chat, "Heard: " + m["text"][:500])
        elif doc:
            name = re.sub(r"[^\w.\- ]", "_", doc.get("file_name") or "file")[-80:].lstrip(".") or "file"
            INBOX.mkdir(parents=True, exist_ok=True)
            path = INBOX / ("%d_%s" % (time.time(), name))
            path.write_bytes(download(tg, token, doc["file_id"]))
            m["text"] = "A file was saved at %s. %s" % (
                path, m.get("caption") or "Read it with the document tool and summarize it.")
    except Exception as e:
        tg.send_message(token, chat, "Could not read it: %s" % str(e).replace(token, "***")[:200])


def attach(bot):
    tg = bot.tg
    plain_call, plain_approver, plain_handle = tg.call, bot._approver, bot._handle

    def call(token, method, params=None, *args, **kwargs):
        chat = (params or {}).get("chat_id")
        if method in ("sendMessage", "sendDocument", "sendPhoto") and THREADS.get(chat):
            params = dict(params, message_thread_id=THREADS[chat])
        return plain_call(token, method, params, *args, **kwargs)

    def get_updates(token, offset, timeout=30):
        ups = tg.call(token, "getUpdates", {
            "offset": offset, "timeout": timeout,
            "allowed_updates": ["message", "callback_query", "channel_post"],
        }, timeout=timeout + 15, tries=2)
        ups = ups[:1]  # one at a time keeps each reply in its own topic
        for update in ups:
            prepare(tg, token, update)
        return ups

    def approver(token, chat_id, uid, state):
        inner, who = plain_approver(token, chat_id, uid, state), role(uid)

        def limited(tool, summary, level, reason):
            if who == "reader" or (who == "member" and level == "danger"):
                return False
            return inner(tool, summary, level, reason)

        return limited

    def handle(token, chat_id, text, agent):
        uid = int(agent.session.split(":")[1].split("@")[0])
        reply = command(uid, chat_id, text)
        if reply is None and role(uid) == "owner":
            return plain_handle(token, chat_id, text, agent)
        if reply is None:
            # others never reach admin commands and do not get your saved facts
            agent.memory_who = "member-%d" % uid
            reply = agent.say(text)
        tg.send_message(token, chat_id, reply)

    try:
        from . import learn
        plain_context, plain_listing = learn.context, learn.listing
        learn.context = lambda who, text: "" if who.startswith("member-") else plain_context(who, text)
        learn.listing = lambda who=None: ("Only the owner can see this."
                                          if str(who).startswith("member-") else plain_listing(who))
    except ImportError:
        pass
    tg.call, tg.get_updates = call, get_updates
    bot._approver, bot._handle = approver, handle
