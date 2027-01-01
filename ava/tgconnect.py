"""Telegram messages that connect, change or remove WhatsApp (owner only)."""
import shutil
import time

from . import config
from .cronlib import HOME
from .providers import telegram as tg

DIR = HOME / "whatsapp"
FLAG = DIR / "restart_now"
BN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
HELP = ("WhatsApp কমান্ড:\n"
        "/wa 8801AAAAAAAAA 8801BBBBBBBBB - যুক্ত করুন (আগেরটা AVA-র নাম্বার, পরেরটা আপনার)\n"
        "/wa code - নতুন কোড\n"
        "/wa notify 8801XXXXXXXXX - connect হলে যে নাম্বারে মেসেজ যাবে\n"
        "/wa off - সংযোগ বাদ দিন")


def phone(value):
    digits = "".join(str(int(c)) for c in value.translate(BN) if c.isdigit())
    if len(digits) == 11 and digits.startswith("01"):
        digits = "88" + digits
    return digits if 10 <= len(digits) <= 15 else ""


def reset(session):
    DIR.mkdir(parents=True, exist_ok=True)
    if session:
        shutil.rmtree(str(DIR / "session"), ignore_errors=True)
    for name in ("told", "last_pair", "last_hello") + (("lids.json", "contacts.json") if session else ()):
        if (DIR / name).exists():
            (DIR / name).unlink()
    FLAG.write_text("1")


def answer(words):
    cfg = config.load()
    wa = cfg.get("whatsapp") or {}
    later = "" if (DIR / "node_modules").exists() else "\nতবে WhatsApp bridge এখনও বসানো হয়নি।"
    if words[:1] == ["off"]:
        cfg.pop("whatsapp", None)
        config.save(cfg)
        reset(True)
        return "বাদ দিলাম। WhatsApp > Linked devices থেকেও ডিভাইসটা সরান।"
    if words[:1] == ["code"]:
        if not wa.get("owner"):
            return HELP
        if (DIR / "session" / "creds.json").exists() and (DIR / "last_hello").exists():
            return "আগে থেকেই যুক্ত আছে। নতুন করে যুক্ত করতে আগে /wa off দিন।"
        reset(False)
        return "নতুন কোড আনছি। এই চ্যাটেই আসবে।" + later
    if words[:1] == ["notify"]:
        number, owner = phone("".join(words[1:])), wa.get("owner")
        if not owner or not number:
            return HELP
        rest = [n for n in wa.get("allowed") or [] if n not in (owner, number)]
        wa["allowed"] = [owner] + ([number] if number != owner else []) + rest
        cfg["whatsapp"] = wa
        config.save(cfg)
        reset(False)
        return "ঠিক আছে। connect হলে +%s নাম্বারে মেসেজ যাবে। এই নাম্বার থেকে কাজও দেওয়া যাবে।" % number
    if words and words[0].lstrip("+")[:1].isdigit():
        numbers = [phone(w) for w in words]
        if len(numbers) > 2 or not all(numbers):
            return "নাম্বার ঠিক নেই। ফাঁকা ছাড়া লিখুন, যেমন 8801XXXXXXXXX।\n\n" + HELP
        owner = numbers[0]
        cfg["whatsapp"] = {"owner": owner, "allowed": list(dict.fromkeys(numbers))}
        config.save(cfg)
        reset(owner != wa.get("owner"))
        return "নাম্বার সেভ হলো। কোড লাগলে ১ মিনিটের মধ্যে এই চ্যাটে আসবে (ava-run চালু থাকতে হবে)।" + later
    now = "যুক্ত করার নাম্বার: +%s" % wa["owner"] if wa.get("owner") else "এখনও নাম্বার দেওয়া হয়নি।"
    return now + "\n\n" + HELP


def attach(bot):
    before = bot._handle

    def handle(token, chat_id, text, agent):
        words = text.strip().split()
        if not words or words[0].split("@")[0].lower() != "/wa":
            return before(token, chat_id, text, agent)
        ids = (config.load().get("telegram") or {}).get("allowed_user_ids") or []
        if not ids or int(ids[0]) != chat_id:
            return tg.send_message(token, chat_id, "এটা শুধু মালিক নিজের চ্যাটে করতে পারবেন।")
        tg.send_message(token, chat_id, answer(words[1:]))

    bot._handle = handle
