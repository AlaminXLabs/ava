"""A neat, grouped list of AVA's tools and skills, made from what is really loaded."""
import re

GROUPS = (
    ("ফাইল ও কোড", (("files", "ফাইল পড়া, খোঁজা, সম্পাদনা"), ("apply_patch", "একসাথে অনেক জায়গায় বদল"),
                    ("archive", "ZIP দেখা, খোলা, বানানো"), ("document", "PDF ও Word থেকে লেখা"),
                    ("canvas", "HTML পেজ ও চার্ট"), ("textcheck", "লেখা যাচাই"),
                    ("execute_code", "Python কোড চালানো"), ("shell", "Termux কমান্ড"),
                    ("process", "ব্যাকগ্রাউন্ড প্রোগ্রাম"), ("apkbuild", "GitHub থেকে APK বানানো"),
                    ("github", "GitHub ব্যবহার"))),
    ("ওয়েব ও খোঁজ", (("web", "ওয়েবে খোঁজা ও পড়া"), ("browser", "টেক্সট ব্রাউজার, লগইন ও ফর্ম"),
                     ("index", "AVA-র নিজের সার্চ ইনডেক্স"), ("learn", "লিংক বা বিষয় পড়ে শেখা"),
                     ("api", "যেকোনো API ডাকা"))),
    ("মেসেজ ও অ্যাকাউন্ট", (("telegram", "Telegram মেসেজ"), ("wa_send", "মালিককে WhatsApp"),
                          ("wa_contact", "অন্যকে WhatsApp"), ("wa_updates", "WhatsApp-এর আসল আপডেট"),
                          ("wa_official", "WhatsApp Cloud API"), ("appchat", "AVA Chat অ্যাপ"),
                          ("botchat", "অন্য বটের সাথে কথা"), ("discord", "Discord"), ("email", "ইমেইল"),
                          ("google", "Google অ্যাকাউন্ট"), ("xaccount", "X (Twitter)"))),
    ("সময় ও পরিকল্পনা", (("calendar", "তারিখ ও ক্যালেন্ডার"), ("timer", "টাইমার ও প্রতিদিনের কাজ"),
                        ("schedule", "পরে বা বারবার কাজ"), ("plan", "বড় কাজ ধাপে ধাপে"),
                        ("subagent", "কাজ ভাগ করে সহকারী"), ("team", "ভূমিকা অনুযায়ী সহকারী দল"))),
    ("ছবি, ভয়েস ও ফোন", (("draw", "ছবি এঁকে Telegram-এ"), ("image", "ছবির ফাইল বানানো"),
                        ("see", "ছবি দেখে বলা"), ("mediakit", "ভয়েস, ভিডিও, ফোন"))),
    ("স্মৃতি ও নিজেকে উন্নত করা", (("memory", "আপনার তথ্য মনে রাখা"), ("session", "আগের কথা খোঁজা"),
                                 ("skills", "কাজের পদ্ধতি সেভ করা"), ("maketool", "নতুন টুল বানানো ও পরীক্ষা"),
                                 ("selftest", "টুল পরীক্ষা"), ("updates", "AVA আপডেট"),
                                 ("agentkit", "বাড়তি ক্ষমতা"), ("workkit", "কাজের বোর্ড ও অফিস"),
                                 ("batch", "একসাথে কয়েকটা টুল"), ("tool_help", "টুল কীভাবে চালাবে"))),
    ("হিসাব ও ছোট টুল", (("toolbox", "দৈনন্দিন ১"), ("toolbox2", "দৈনন্দিন ২"), ("toolbox3", "লাভ, ভ্যাট ইত্যাদি"),
                       ("kit_dev", "ডেভেলপার"), ("kit_files", "সময় ও ফাইল"), ("kit_home", "সংসারের হিসাব"),
                       ("kit_money", "টাকার হিসাব"), ("kit_study", "পড়াশোনা"), ("kit_text", "লেখা"),
                       ("pack_accounting", "হিসাববিজ্ঞান"), ("pack_bangla", "বাংলাদেশ"),
                       ("pack_chemistry", "রসায়ন"), ("pack_code", "এনকোড ও শব্দ"),
                       ("pack_crafts", "দর্জি ও ঘরের কাজ"), ("pack_date", "তারিখ"),
                       ("pack_digital", "কম্পিউটার ও নেটওয়ার্ক"), ("pack_earth", "ভূগোল ও পরিবেশ"),
                       ("pack_factory", "উৎপাদন ও স্টক"), ("pack_file", "ফাইল দেখা"),
                       ("pack_geometry", "জ্যামিতি"), ("pack_marketing", "অনলাইন ব্যবসা"),
                       ("pack_math", "সংখ্যা"), ("pack_mechanics", "বলবিদ্যা"),
                       ("pack_physics_more", "বিদ্যুৎ, আলো, তাপ"), ("pack_random", "এলোমেলো বাছাই"),
                       ("pack_shape", "আকার ও মাপ"), ("pack_text", "লেখা সাজানো"),
                       ("pack_trade", "ব্যবসার টাকা"), ("pack_web", "ডাটা ও ওয়েব ফরম্যাট"))),
)
OTHER = "অন্যান্য ও নিজের বানানো"
SETUP = ("telegram", "wa_send", "wa_contact", "wa_updates", "wa_official", "discord", "email",
         "google", "xaccount", "github", "api")

ASK = re.compile(
    r"^\s*(?:(?:please\s+)?(?:show|list|give|tell)(?:\s+me)?(?:\s+(?:all|the|your|of|my))*\s+(?:skills?|tools?)"
    r"(?:\s*(?:and|&|,)\s*(?:your\s+)?(?:skills?|tools?))?(?:\s+list)?(?:\s+please)?"
    r"|what\s+(?:tools|skills)(?:\s+and\s+(?:tools|skills))?\s+do\s+you\s+have"
    r"|(?:(?:তোমার|আপনার|আভার|তোর)\s+)?(?:(?:সব|সকল|all)\s+)?(?:টুল|স্কিল|tools?|skills?)(?:\s?(?:গুলো|গুলা|সমূহ|স))?"
    r"(?:\s*(?:ও|এবং|আর|and)\s*(?:টুল|স্কিল|tools?|skills?)(?:\s?(?:গুলো|গুলা|সমূহ|স))?)?"
    r"(?:\s+সব)?(?:\s+(?:এর|র))?(?:\s+(?:লিস্ট|তালিকা))?\s+(?:দেখাও|দেখান|দেখা|দাও|দিন|বলো|বলুন|কি কি|কী কী))"
    r"\s*[।?!.]*\s*$", re.I)
ONE = re.compile(r"^\s*(?:/tools|tools|টুল)\s+([0-9০-৯]{1,2})\s*$", re.I)
DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def registry():
    from . import tools
    refresh = getattr(tools.REGISTRY, "refresh", None)
    if refresh:
        refresh()
    return tools.REGISTRY


def subs(module):
    return getattr(module, "TOOLS", None) or {}


def grouped(reg):
    """[(title, [(name, what)])] with only what is loaded; unlisted tools go last."""
    left = dict(reg)
    out = []
    for title, rows in GROUPS:
        found = [(n, what) for n, what in rows if left.pop(n, None) is not None]
        out.append((title, found))
    rest = []
    for name in sorted(left):
        words = " ".join(str(getattr(left[name], "DESCRIPTION", "")).split("args")[0].split())
        rest.append((name, words[:45].rstrip(" .")))
    out.append((OTHER, rest))
    return [(title, rows) for title, rows in out if rows]


def skill_rows():
    try:
        from .tools import skills
        return skills.index()
    except Exception:       # a broken skill file must not hide the tool list
        return []


def overview():
    reg = registry()
    small = sum(len(subs(m)) for m in reg.values())
    out = ["**AVA-র টুল ও স্কিল**",
           "প্রধান টুল %d টি, এর কয়েকটার ভেতরে ছোট হিসাব/কাজ %d টি" % (len(reg), small), ""]
    for number, (title, rows) in enumerate(grouped(reg), 1):
        inside = sum(len(subs(reg[n])) for n, _ in rows)
        extra = ", ভেতরে %d" % inside if inside else ""
        out.append("**%d. %s** (%d টি%s)" % (number, title, len(rows), extra))
        names = [what if inside else n for n, what in rows]
        out.append("   " + ", ".join(names))
    skills = skill_rows()
    out += ["", "**স্কিল (সেভ করা পদ্ধতি): %d টি**" % len(skills)]
    kinds = {}
    for name, _, category in skills:
        kinds.setdefault(category or "general", []).append(name)
    for kind in sorted(kinds):
        out.append("   %s: %s" % (kind, ", ".join(sorted(kinds[kind]))))
    out += ["", "কোনো ভাগ বিস্তারিত দেখতে লিখুন: টুল 1 (বা /tools 1)",
            "Telegram, WhatsApp, ইমেইল, Google, X, GitHub ইত্যাদি আগে সেটআপ করা লাগে।"]
    return "\n".join(out)


def detail(number):
    reg = registry()
    groups = grouped(reg)
    if not 1 <= number <= len(groups):
        return "১ থেকে %d এর মধ্যে নম্বর দিন।" % len(groups)
    title, rows = groups[number - 1]
    out = ["**%d. %s**" % (number, title)]
    for name, what in rows:
        note = " (সেটআপ লাগে)" if name in SETUP else ""
        count = len(subs(reg[name]))
        out.append("- %s: %s%s%s" % (name, what, " - %d টি" % count if count else "", note))
        if count:
            out.append("   " + ", ".join(subs(reg[name])))
    return "\n".join(out)


def answer(text):
    """The list for a question about tools, or None."""
    t = str(text).strip()
    one = ONE.match(t)
    if one:
        return detail(int(one.group(1).translate(DIGITS)))
    return overview() if len(t) < 90 and ASK.match(t) else None


def attach(Agent):
    plain_say = Agent.say

    def say(self, text):
        found = answer(text)
        if found is None:
            return plain_say(self, text)
        self.history += [{"role": "user", "content": text},
                         {"role": "assistant", "content": "(আমি টুল ও স্কিলের সাজানো তালিকা দেখিয়েছি।)"}]
        self._changed()
        return found

    Agent.say = say


def attach_chat(space):
    """`/tools` and `/tools N` in `ava chat`."""
    plain_command = space["command"]

    def command(text, agent, cfg):
        word, _, rest = text.partition(" ")
        if word != "/tools":
            return plain_command(text, agent, cfg)
        number = rest.strip().translate(DIGITS)
        space["show"](detail(int(number)) if number.isdigit() else overview())
        return True

    space["command"] = command
    space["HELP"] = tuple((n, "সাজানো টুল তালিকা (/tools 1)") if n == "/tools" else (n, w) for n, w in space["HELP"])
