"""Keeps what AVA finds online: searchable on the phone, copied to a storage bot."""
import hashlib
import json
import os
import threading

from . import memorydb
from .cronlib import HOME

BOT = HOME / "whatsapp" / "storage.json"
SEEN = HOME / "knowledge_seen.txt"


def bot():
    try:
        return json.loads(BOT.read_text())
    except (OSError, ValueError):
        return {}


def set_bot(token, chat_id):
    BOT.parent.mkdir(parents=True, exist_ok=True)
    BOT.write_text(json.dumps({"token": token, "chat": chat_id}))
    os.chmod(BOT, 0o600)


def _send(token, chat, text):
    from .providers import telegram as tg
    try:
        tg.send_message(token, chat, text)
    except tg.TelegramError:
        pass


def save(topic, body):
    text = "%s\n%s" % (topic[:200], body[:3500])
    key = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    if SEEN.is_file() and key in SEEN.read_text():
        return
    HOME.mkdir(parents=True, exist_ok=True)
    with open(SEEN, "a") as f:
        f.write(key + "\n")
    memorydb.log("web", "owner", "knowledge", text)
    b = bot()
    if b:
        threading.Thread(target=_send, args=(b["token"], b["chat"],
                         "📚 ID %s\n%s" % (key, memorydb._clean(text))), daemon=True).start()


# WORK_LOG: every talk and how it was done, copied to the storage bot at once
import queue
import time

_OUT = queue.Queue()
_WORKER = []


def _pump():
    while True:
        b, text = _OUT.get()
        _send(b["token"], b["chat"], text)
        time.sleep(1)


def record(source, who, asked, answer, steps):
    done = "\n".join("%s %s %s" % ("❌" if str(r).startswith(("ERROR", "DENIED")) else "✅",
                                   n, str(a)[:200]) for n, a, r in steps[-15:])
    text = "🗂️ %s | %s\n👤 আপনি: %s\n🤖 AVA: %s\n🔧 যেভাবে করেছে:\n%s" % (
        time.strftime("%Y-%m-%d %H:%M:%S"), source, str(asked)[:1000],
        str(answer)[:1500], done or "সরাসরি উত্তর")
    text = memorydb._clean(text)
    memorydb.log("work", who, "work", text)
    b = bot()
    if b:
        if not _WORKER:
            _WORKER.append(threading.Thread(target=_pump, daemon=True))
            _WORKER[0].start()
        _OUT.put((b, text))


# CLEAN_RECORD
_before_clean_record = record


def record(source, who, asked, answer, steps):
    from .clean import clean
    _before_clean_record(source, who, asked, clean(answer, str(asked))[0], steps)
