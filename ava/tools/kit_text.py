"""Ten text helpers."""
import collections
import re

NAME = "kit_text"
TOOLSET = "toolbox"


def _text(a):
    text = str(a.get("text", ""))
    if not text.strip():
        raise ValueError("missing text")
    return text[:20000]


def word_freq(a):
    words = re.findall(r"[^\s.,;:!?।\"'()\[\]{}]+", _text(a).lower())
    return "\n".join("%s: %d" % kv for kv in collections.Counter(words).most_common(20))


def change_case(a):
    text, to = _text(a), str(a.get("to", "upper"))
    words = re.findall(r"[A-Za-z0-9]+", text)
    made = {"upper": text.upper(), "lower": text.lower(), "title": text.title(),
            "snake": "_".join(w.lower() for w in words),
            "camel": "".join(w.lower() if i == 0 else w.title() for i, w in enumerate(words))}
    if to not in made:
        raise ValueError("to must be: " + ", ".join(made))
    return made[to]


def sort_lines(a):
    reverse = str(a.get("reverse", "")).lower() in ("yes", "true", "1")
    return "\n".join(sorted(_text(a).splitlines(), key=str.lower, reverse=reverse))


def unique_lines(a):
    return "\n".join(dict.fromkeys(line.strip() for line in _text(a).splitlines() if line.strip()))


def find_contacts(a):
    text = _text(a)
    found = [("emails", re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]*\w", text)),
             ("phones", re.findall(r"(?<!\d)(?:\+?88)?01[3-9]\d{8}(?!\d)", text)),
             ("links", re.findall(r"https?://[^\s<>\"']+", text))]
    return "\n".join("%s: %s" % (k, ", ".join(dict.fromkeys(v)) or "none") for k, v in found)


def slug(a):
    return re.sub(r"[^a-z0-9\u0980-\u09ff]+", "-", _text(a).lower()).strip("-")


def reverse_text(a):
    return _text(a)[::-1]


def roman(a):
    n = int(a.get("number", 0))
    if not 0 < n < 4000:
        raise ValueError("number must be 1 to 3999")
    out = ""
    for value, mark in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                        (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        count, n = divmod(n, value)
        out += mark * count
    return out


MORSE = dict(zip("abcdefghijklmnopqrstuvwxyz0123456789",
                 ".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - "
                 "..- ...- .-- -..- -.-- --.. ----- .---- ..--- ...-- ....- ..... -.... --... ---.. "
                 "----.".split()))


def morse(a):
    text = _text(a).lower()
    if a.get("do") == "decode":
        back = {v: k for k, v in MORSE.items()}
        return " ".join("".join(back.get(c, "?") for c in word.split()) for word in text.split("/"))
    return " / ".join(" ".join(MORSE[c] for c in word if c in MORSE) for word in text.split())


def password_strength(a):
    text = str(a.get("text", ""))
    kinds = sum(bool(re.search(p, text)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^\w]"))
    if len(text) >= 14 and kinds >= 3:
        verdict = "strong"
    elif len(text) >= 10 and kinds >= 2:
        verdict = "medium"
    else:
        verdict = "weak"
    return "%s (%d characters, %d kinds)" % (verdict, len(text), kinds)


TOOLS = {f.__name__: f for f in (word_freq, change_case, sort_lines, unique_lines, find_contacts,
                                 slug, reverse_text, roman, morse, password_strength)}
DESCRIPTION = (
    'Text helpers. args: {"tool": <name>, ...}. word_freq {text}; change_case {text, to: '
    'upper|lower|title|snake|camel}; sort_lines {text, reverse}; unique_lines {text}; '
    'find_contacts {text}; slug {text}; reverse_text {text}; roman {number}; '
    'morse {text, do: encode|decode}; password_strength {text}')


def check(args):
    return ("safe", "local helper") if args.get("tool") in TOOLS else ("deny", "unknown tool")


def summarize(args):
    return "kit_text %s" % args.get("tool", "")


def run(args, cwd=None):
    tool = TOOLS.get(args.get("tool"))
    if not tool:
        return "ERROR: unknown tool. Use: " + ", ".join(TOOLS)
    try:
        return tool(args) or "(nothing)"
    except (ValueError, TypeError, KeyError) as e:
        return "ERROR: %s" % e
