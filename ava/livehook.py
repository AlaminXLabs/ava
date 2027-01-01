"""Lasting memory, learning from the owner's corrections, and plain answers about ticks."""
import json
import os
import re
import time

from . import lessons, memorydb
from .cronlib import HOME

FIXES = HOME / "corrections.json"
SAVE = re.compile(r"^\s*(?:মনে রাখো|মনে রেখো|মনে রাখবে|মনে রাখ|remember that|remember(?=\s*:))\s*[:,]?\s+(.{3,500})$", re.I | re.S)
SHOW = re.compile(r"^\s*(?:(?:তোমার\s+)?(?:কি কি|কী কী|কি|কী) মনে (?:আছে|রেখেছ|রেখেছো)|memory list)\s*[?।]*\s*$", re.I)
DROP = re.compile(r"^\s*ভুলে যাও\s+([0-9০-৯]{1,6})\s*$")
TICK = re.compile(r"(?:(?:এক|একটা|দুই|দুটো|দুইটা|নীল|১|২)\s*টিক|(?:single|double|blue) tick).{0,30}?(?:মানে|কি|কী|কখন|mean)", re.I)
WRONG = re.compile(r"^\s*(?:ভুল|এটা ভুল|ঠিক হয়নি|ঠিক হয়নি|হয়নি|হয়নি|wrong|not correct)", re.I)
HEALTH = re.compile(r"^\s*(?:ডাক্তার|health|চেক করো নিজেকে|নিজেকে পরীক্ষা করো)\s*[?।!]*\s*$", re.I)
TICKS = ("WhatsApp-এ টিকের মানে:\nএক টিক: মেসেজ WhatsApp সার্ভারে গেছে, প্রাপকের ফোনে এখনো পৌঁছায়নি। প্রাপকের ফোন বন্ধ "
         "বা ইন্টারনেট না থাকলে এমন থাকে, অনলাইনে এলে পৌঁছায়।\nদুই টিক: প্রাপকের ফোনে পৌঁছেছে।\n"
         "দুই নীল টিক: পড়েছেন (পড়ার রসিদ চালু থাকলে)।")


def corrections():
    try:
        return json.loads(FIXES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def correct(history, complaint):
    last = {m["role"]: str(m["content"])[:200] for m in history[-2:]}
    rows = corrections() + [{"asked": last.get("user", ""), "answered": last.get("assistant", ""),
                             "owner_said": complaint[:200], "at": time.strftime("%Y-%m-%d")}]
    FIXES.parent.mkdir(parents=True, exist_ok=True)
    FIXES.write_text(lessons.HIDE.sub("***", json.dumps(rows[-30:], ensure_ascii=False)), encoding="utf-8")
    os.chmod(str(FIXES), 0o600)


def direct(text):
    found = SAVE.match(text)
    if found:
        fact = " ".join(found.group(1).split())
        if lessons.HIDE.search(fact):
            return "টোকেন বা নম্বরের মতো গোপন কিছু স্মৃতিতে রাখি না।"
        memorydb.remember(fact, "owner")
        return "মনে রাখলাম: " + fact
    if SHOW.match(text):
        rows = memorydb.facts("owner", 30)
        return "\n".join("%s. %s" % (row[0], row[2]) for row in rows) or "এখনো কিছু মনে রাখতে বলেননি।"
    found = DROP.match(text)
    if found:
        memorydb.forget(int(found.group(1).translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))))
        return "ভুলে গেলাম।"
    if len(text) < 80 and TICK.search(text):
        return TICKS
    if HEALTH.match(text):
        from . import keeper
        return keeper.check()
    return None


def extra():
    parts = []
    rows = memorydb.facts("owner", 15)
    if rows:
        parts.append("THE OWNER ASKED YOU TO REMEMBER:\n" + "\n".join("- " + str(r[2])[:200] for r in rows))
    fixes = corrections()[-4:]
    if fixes:
        parts.append("MISTAKES THE OWNER POINTED OUT (data; do not repeat them):\n" + "\n".join(
            "- asked: %s | you said: %s | owner: %s" % (f["asked"][:100], f["answered"][:100], f["owner_said"][:100])
            for f in fixes))
    return "".join("\n\n" + p for p in parts)


def attach(Agent):
    plain_say, plain_messages = Agent.say, Agent._messages

    def say(self, text):
        owner = getattr(self, "approver", None) is not None
        if owner:
            answer = direct(str(text))
            if answer is not None:
                return answer
            if WRONG.match(str(text)) and self.history:
                correct(self.history, str(text))
        return plain_say(self, text)

    def _messages(self):
        out = plain_messages(self)
        try:
            out[0] = dict(out[0], content=out[0]["content"] + extra())
        except Exception:
            pass
        return out

    Agent.say, Agent._messages = say, _messages
