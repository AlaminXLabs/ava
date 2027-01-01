"""Telegram commands for the owner only: /study and /evolve."""
from . import config
from .providers import telegram as tg


def answer(words):
    name = words[0].split("@")[0].lower()
    if name == "/study":
        from . import study
        try:
            return study.study(" ".join(words[1:]))
        except Exception as error:
            return "হলো না: %s" % str(error)[:300]
    from . import evolution
    return evolution.command(words[1:])


def attach(bot):
    before = bot._handle

    def handle(token, chat_id, text, agent):
        words = text.strip().split()
        if not words or words[0].split("@")[0].lower() not in ("/study", "/evolve"):
            return before(token, chat_id, text, agent)
        ids = (config.load().get("telegram") or {}).get("allowed_user_ids") or []
        if not ids or int(ids[0]) != chat_id:
            return tg.send_message(token, chat_id, "এটা শুধু মালিক নিজের চ্যাটে করতে পারবেন।")
        tg.send_message(token, chat_id, "কাজ করছি...")
        tg.send_message(token, chat_id, answer(words))

    bot._handle = handle
