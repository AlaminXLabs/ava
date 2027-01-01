"""Faster replies: common questions need no AI model, and the model reads a shorter tool list."""
import re
import unicodedata

def nfc(text):
    """Bengali keyboards write letters like য় in two ways; compare them as one."""
    return unicodedata.normalize("NFC", str(text))


DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
ALIASES = {
    "katha": "কাঠা katha", "bigha": "বিঘা bigha", "shotok": "শতক শতাংশ ডেসিমেল shotok decimal",
    "sqft": "বর্গফুট স্কয়ারফুট sqft squarefeet squarefoot", "sqm": "বর্গমিটার sqm", "acre": "একর acre",
    "kg": "কেজি কিলোগ্রাম kg", "gram": "গ্রাম gram", "tola": "ভরি তোলা tola vori bhori", "ana": "আনা ana",
    "maund": "মণ মন maund", "seer": "সের seer", "pound": "পাউন্ড pound lb",
    "m": "মিটার meter metre", "km": "কিলোমিটার কিমি km kilometer", "cm": "সেন্টিমিটার cm", "foot": "ফুট ফিট foot feet ft",
    "inch": "ইঞ্চি inch inches", "mile": "মাইল mile miles", "yard": "গজ yard", "hat": "হাত",
    "litre": "লিটার litre liter", "ml": "মিলিলিটার ml",
    "second": "সেকেন্ড second seconds", "minute": "মিনিট minute minutes", "hour": "ঘণ্টা ঘন্টা hour hours",
    "day": "দিন day days", "week": "সপ্তাহ week weeks",
    "kb": "কেবি kb", "mb": "এমবি mb", "gb": "জিবি gb", "tb": "টিবি tb",
}
UNITS = {nfc(word): unit for unit, words in ALIASES.items() for word in words.split()}
# longest first, so that "কিলোমিটার" is not read as "মিটার"
WORD = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
CONVERT = re.compile(nfc(r"^(\d+(?:\.\d+)?)\s*(%s)(?:ে|য়|এ|তে| এ| তে)?\s*(?:সমান |মানে |= ?|to |in )?(?:কত\s*)?(%s)"
                     r"(?:\s*(?:কত))?(?:\s*(?:হবে|হয়))?\s*[?।]*$") % (WORD, WORD), re.I)
PHONE = re.compile(nfc(r"^(?:আমার |আমার ফোনের |ফোনের )?(র‍্যাম|র‌্যাম|র্যাম|ram|স্টোরেজ|storage|ব্যাটারি|battery)"
                   r"(?:\s*(?:কত|দেখো|দেখাও|কেমন|আছে|খালি))*\s*[?।]*$"), re.I)


def instant(text):
    """-> a ready answer, or None to let the model handle it."""
    t = " ".join(nfc(text).split()).translate(DIGITS).lower()
    t = re.sub(nfc(r"(স্কয়ার|স্কোয়ার|square) (ফুট|ফিট|feet|foot)"), "sqft", t)
    if len(t) > 60:
        return None
    found = CONVERT.match(t)
    if found:
        from .tools import my_convert
        value, source, target = float(found.group(1)), UNITS[found.group(2)], UNITS[found.group(3)]
        name = "%s_to_%s" % (source, target)
        if name in my_convert.TOOLS:
            return my_convert.run({"tool": name, "value": value})
        return None
    found = PHONE.match(t)
    if found:
        from .tools import my_handy
        word = found.group(1)
        kind = "storage" if word in (nfc("স্টোরেজ"), "storage") else "battery" if word in (nfc("ব্যাটারি"), "battery") else "ram"
        answer = my_handy.run({"tool": kind})
        return None if answer.startswith("ERROR") else answer
    return None


def short_list(fast2):
    """Full help only for likely tools; the rest are just named."""
    def compact(topic):
        from . import tools, toolsets
        full, others = [], []
        for name, mod in list(tools.REGISTRY.items()):
            if not toolsets.usable(name, mod)[0]:
                continue
            pattern = fast2.WORDS.get(name)
            if name in fast2.CORE or (pattern and re.search(nfc(pattern), nfc(topic), re.I)):
                full.append("- %s: %s" % (name, mod.DESCRIPTION))
            else:
                others.append(name)
        text = "\n".join(full) + (
            "\nOther tools (get their arguments with tool_help first): " + ", ".join(others) +
            "\nFor several independent lookups use ONE batch call.")
        if tools.skills:
            text += tools.skills.prompt_block()[:2500]
        return text

    fast2.compact = compact


def attach(Agent):
    plain_say = Agent.say

    def say(self, text):
        try:
            answer = instant(text)
        except Exception:
            answer = None
        if answer is None:
            return plain_say(self, text)
        self.history += [{"role": "user", "content": str(text)}, {"role": "assistant", "content": answer}]
        self._changed()
        return answer

    Agent.say = say
