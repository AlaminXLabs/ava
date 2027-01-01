"""Files sent in Telegram or WhatsApp: learn from them, or hand them to AVA."""
import os
import re
import shutil
import sqlite3
import time
import zipfile

from . import library

LEARN = re.compile(r"^\s*/?(learn|shikho|শেখো|শেখ|শিখো|শিখে রাখো|মনে রাখো)\b", re.I)
SAVED = re.compile(r"^A file was saved at (.+?)\. (?=\S)(.*)$", re.S)


def learn(path):
    try:
        return library.add(path)
    except (OSError, ValueError, sqlite3.Error, zipfile.BadZipFile) as error:
        return "শেখা গেল না: %s" % error


def request(path, caption):
    return ("A file was saved at %s. Use the library tool (do=read) to read it, then: %s"
            % (path, caption or "tell me briefly what is in it."))


def attach_telegram(bot):
    before = bot._handle

    def handle(token, chat_id, text, agent):
        found = SAVED.match(str(text))
        if found:
            path, caption = found.group(1), found.group(2)
            owner = not str(getattr(agent, "memory_who", "") or "").startswith(("member-", "chat-"))
            if owner and LEARN.match(caption):
                return bot.tg.send_message(token, chat_id, learn(path))
            if caption.startswith("Read it with the document tool"):
                caption = ""
            text = request(path, caption)
        return before(token, chat_id, text, agent)

    bot._handle = handle


def attach_whatsapp(bot):
    plain_get = bot.Bridge.get

    def get(self, timeout):
        event = plain_get(self, timeout)
        if event and event.get("type") == "message" and event.get("file"):
            source = bot.DIR / "files" / os.path.basename(str(event["file"]))
            library.INBOX.mkdir(parents=True, exist_ok=True)
            name = re.sub(r"[^\w.\- ]", "_", str(event.get("name") or "file"))[-80:].lstrip(".") or "file"
            target = library.INBOX / ("%d_%s" % (time.time(), name))
            shutil.move(str(source), str(target))
            caption = str(event.get("caption") or "")
            if LEARN.match(caption):
                self.send(event["from"], learn(str(target)))
                return None
            event["text"] = request(target, caption)
        return event

    bot.Bridge.get = get
