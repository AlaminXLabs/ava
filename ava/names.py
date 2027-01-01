"""AVA's own name and the owner's name, asked once after the first install.

  python -m ava.names        ask (or change) both names in Termux
"""
import json
import os
import re
import sys

from .cronlib import HOME

FILE = HOME / "names.json"
ASK = ("প্রথমবার তাই জিজ্ঞেস করছি: আমার কী নাম রাখবেন, আর আপনার নাম কী?\n"
       "এভাবে লিখুন: তোমার নাম রিয়া, আমার নাম করিম")
END = r"(?=\s*(?:[,।.!\n]|আমার নাম|তোমার নাম|আপনার নাম|$))"
TAIL = r"(?:\s+(?:রাখলাম|দিলাম|রাখো|হলো|হল))?"
MINE = re.compile(r"(?:আমার নাম|my name is)\s*[:\-]?\s*([^,।.!?\n]{1,30}?)" + TAIL + END, re.I)
YOURS = re.compile(r"(?:তোমার নাম|আপনার নাম|your name is)\s*[:\-]?\s*([^,।.!?\n]{1,30}?)" + TAIL + END, re.I)
QUESTION = re.compile(r"\?|(?:^|\s)(?:কি|কী|what|মনে আছে|জানো|বলো|বলুন)(?:$|\s|।)", re.I)


NOT_NAME = ("দিয়ে", "দিয়ে", "বানাও", "লেখো", "লিখো", "লেখ", "করো", "কর", "করুন", "দাও", "দিন", "একটা", "থেকে",
            "বদলাও", "বদলে", "ফাইল", "নাকি", "ভুল", "ঠিক", "না", "to", "not", "the", "a", "in")


def name_like(value):
    words = clean(value).split()
    return 0 < len(words) <= 3 and not any(w in NOT_NAME for w in words)


def load():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(data):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = str(FILE) + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.chmod(temp, 0o600)
    os.replace(temp, str(FILE))


def clean(value):
    value = " ".join(str(value).split()).strip(" \"'")[:30]
    return "" if value.startswith("#") else value


def handle(text):
    """-> a reply when the message only tells names, else None."""
    text = str(text).strip()
    if len(text) > 100 or QUESTION.search(text):
        return None
    mine, yours = MINE.search(text), YOURS.search(text)
    if not mine and not yours:
        return None
    if not all(name_like(found.group(1)) for found in (mine, yours) if found):
        return None
    rest = YOURS.sub("", MINE.sub("", text))
    if rest.strip(" ,।.!\n") not in ("", "আর", "এবং", "and"):
        return None
    data = load()
    if yours:
        data["ava"] = clean(yours.group(1))
    if mine:
        data["owner"] = clean(mine.group(1))
    save(data)
    out = "ঠিক আছে। আমার নাম %s" % data.get("ava", "AVA")
    if data.get("owner"):
        out += ", আর আপনার নাম %s" % data["owner"]
    return out + "। মনে রাখলাম।"


def prompt():
    data = load()
    out = ""
    if data.get("ava"):
        out += "\n\nThe owner named you %s; use that name for yourself." % json.dumps(data["ava"], ensure_ascii=False)
    if data.get("owner"):
        out += "\nThe owner's name is %s." % json.dumps(data["owner"], ensure_ascii=False)
    if out:
        out += ("\nDo tasks without the owner having to say any name, and do not put these names into your "
                "replies or work unless asked.")
    return out


def question_once():
    """The question, the first time only and only while a name is missing."""
    data = load()
    if (data.get("ava") and data.get("owner")) or data.get("asked"):
        return ""
    data["asked"] = True
    save(data)
    return ASK


def main():
    data = load()
    try:
        ava = clean(input("আমার কী নাম রাখবেন? [%s]: " % data.get("ava", "AVA"))) or data.get("ava", "AVA")
        owner = clean(input("আপনার নাম কী? [%s]: " % data.get("owner", ""))) or data.get("owner", "")
    except (EOFError, KeyboardInterrupt):
        print("\nবদলানো হয়নি।")
        return 1
    data.update(ava=ava, owner=owner, asked=True)
    save(data)
    print("মনে রাখলাম। আমার নাম %s%s।" % (ava, ", আপনার নাম " + owner if owner else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
