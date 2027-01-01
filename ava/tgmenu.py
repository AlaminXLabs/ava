"""Telegram menu buttons: send "menu" to get them. Each button sends a normal command."""
import re

ASKED = re.compile(r"(?i)^\s*(/menu|menu|মেনু)\s*$")
BUTTONS = [["show tasks", "status"], ["continue", "stop"],
           ["what did you learn", "models"], ["show logs", "hide menu"]]


def attach(bot):
    before = bot._handle

    def handle(token, chat_id, text, agent):
        if ASKED.match(text):
            markup = {"keyboard": [[{"text": t} for t in row] for row in BUTTONS],
                      "resize_keyboard": True}
            bot.tg.call(token, "sendMessage", {"chat_id": chat_id, "text": "AVA menu",
                                               "reply_markup": markup})
        elif text.strip().lower() == "hide menu":
            bot.tg.call(token, "sendMessage", {"chat_id": chat_id, "text": "Menu hidden.",
                                               "reply_markup": {"remove_keyboard": True}})
        else:
            before(token, chat_id, text, agent)

    bot._handle = handle
