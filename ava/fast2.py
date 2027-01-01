"""Faster work: short tool list, several calls at once, instant answers, careful writing."""
import ast
import datetime
import json
import operator
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import memorydb, tools

CORE = ("shell", "files", "web", "memory", "batch", "tool_help")
WORDS = {
    "apkbuild": "apk|build", "appchat": "ava chat|group|channel|গ্রুপ", "botchat": "bot|বট",
    "browser": "browser|login|log in|form|ব্রাউজার|লগইন", "discord": "discord", "draw": "draw|picture|ছবি|আঁক",
    "email": "mail|email|ইমেইল|মেইল", "github": "github|repo|গিটহাব", "google": "google|drive|calendar|গুগল",
    "image": "image|photo|ছবি", "index": "index|crawl|ইনডেক্স", "learn": "learn|শেখ|সংগ্রহ",
    "maketool": "tool|টুল", "mediakit": "voice|video|camera|location|battery|clipboard|notify|ভয়েস|ভিডিও|ক্যামেরা|ব্যাটারি",
    "plan": "plan|step|পরিকল্পনা|ধাপ", "schedule": "schedule|remind|every|daily|মনে করিয়ে|প্রতিদিন|পরে",
    "see": "see|look at|photo|ছবি|দেখো", "selftest": "test|পরীক্ষা", "skills": "skill|স্কিল",
    "subagent": "research|agents|গবেষণা", "telegram": "telegram|টেলিগ্রাম",
    "toolbox": "calc|unit|land|gold|emi|zakat|expense|weather|prayer|currency|খরচ|হিসাব|নামাজ|আবহাওয়া|যাকাত",
    "toolbox2": "income|debt|budget|savings|dps|bill|birthday|contact|shopping|bmi|বাজার|দেনা|পাওনা|বাজেট",
    "toolbox3": "profit|vat|stock|attendance|cgpa|json|hash|uuid|লাভ|স্টক|হাজিরা",
    "kit_text": "word|case|sort|slug|roman|morse|password|শব্দ|পাসওয়ার্ড",
    "kit_money": "loan|average|overtime|cash|note|ঋণ|কিস্তি|গড়|ভাঙি",
    "kit_files": "time|calendar|find|recent|backup|ফাইল|সময়|ক্যালেন্ডার|খোঁজ",
    "kit_study": "table|factor|area|marks|flashcard|নামতা|ক্ষেত্রফল|নম্বর",
    "kit_home": "price|warranty|lent|meter|rent|milk|দাম|বিদ্যুৎ|ভাড়া|দুধ|ধার",
    "kit_dev": "regex|jwt|port|todo|version|chmod|csv|কোড",
    "workkit": "board|pdf|docx|xlsx|zip|word|batch|ফাইল", "archive": "zip|জিপ", "document": "pdf|docx|ডকুমেন্ট",
    "xaccount": "twitter|tweet", "agentkit": "agent", "api": "api|token|এপিআই",
    "execute_code": "python|code|script|compute|কোড|পাইথন", "process": "server|background|process|চালু|সার্ভার",
    "session": "earlier|history|said|আগে|গতকাল|বলেছিলাম", "apply_patch": "patch|fix|edit|ঠিক করো|বদল",
    "canvas": "page|html|chart|dashboard|পেজ|চার্ট", "textcheck": "exact|spelling|write|বানান|হুবহু",
}
WRITING = re.compile(r"লিখ|লেখ|write|compose|draft|মেসেজ|message|পাঠা|send|email|post|caption|letter|চিঠি", re.I)
WRITE_RULES = (
    "\n\nCAREFUL WRITING (required now):\n"
    "1. Copy names, model names, API names, URLs, keys' names, numbers and code letter for letter.\n"
    "2. Text the user quoted must appear exactly as quoted.\n"
    "3. Short answers still need full, correct words; never cut a word or mix scripts.\n"
    "4. Do not add, translate or 'improve' anything the user did not ask for.\n"
    "5. Before answering, read your text once against the user's message.")
_local = threading.local()


def compact(topic):
    """Full help only for the tools this task is likely to need."""
    from . import toolsets
    lines = []
    for name, mod in list(tools.REGISTRY.items()):
        if not toolsets.usable(name, mod)[0]:
            continue
        pattern = WORDS.get(name)
        if name in CORE or (pattern and re.search(pattern, topic, re.I)):
            lines.append("- %s: %s" % (name, mod.DESCRIPTION))
        else:
            lines.append("- %s: %s" % (name, mod.DESCRIPTION.split(". ")[0][:60]))
    text = "\n".join(lines) + (
        "\nBefore using a tool that shows only a short line, get its arguments with tool_help."
        "\nFor several independent lookups use ONE batch call.")
    if tools.skills:
        text += tools.skills.prompt_block()[:2500]
    return text


def _sum(node):
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
    if isinstance(node, ast.Constant) and type(node.value) in (int, float) and abs(node.value) < 1e12:
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in ops:
        return ops[type(node.op)](_sum(node.left), _sum(node.right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_sum(node.operand)
    raise ValueError("not a sum")


def instant(text):
    """Answers that need no AI model at all. -> reply or None"""
    t = str(text).strip().rstrip("?।=").strip().lower()
    plain = t.translate(str.maketrans("০১২৩৪৫৬৭৮৯×÷", "0123456789*/"))
    if (re.fullmatch(r"[\d\s.+\-*/()x]{3,60}", plain) and re.search(r"\d\s*[+\-*/x]\s*[\d(]", plain)
            and not re.search(r"\d+-\d+-\d+|(?<![\d.])0\d|\d{7,}-", plain)):
        try:
            value = _sum(ast.parse(plain.replace("x", "*"), mode="eval").body)
            return "%g" % value if abs(value) < 1e15 else str(value)
        except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, RecursionError):
            return None
    now = datetime.datetime.now()
    if re.fullmatch(r"(এখন )?(কয়টা বাজে|কটা বাজে|সময় কত)|what time is it( now)?|time now", t):
        return now.strftime("%I:%M %p")
    if re.fullmatch(r"(আজ কত তারিখ|আজকের তারিখ( কত)?)|what is (the date|today's date)|today's date", t):
        return now.strftime("%d %B %Y, %A")
    if re.fullmatch(r"(ব্যাটারি কত( আছে)?)|battery( level| status)?", t):
        try:
            data = json.loads(subprocess.check_output(["termux-battery-status"], timeout=8).decode())
            return "Battery %s%% (%s)" % (data.get("percentage"), str(data.get("status", "")).lower())
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
    if re.fullmatch(r"(স্টোরেজ কত( আছে| খালি)?)|free storage|storage left", t):
        return "Free storage: %.1f GB" % (shutil.disk_usage(str(Path.home())).free / 1e9)
    return None


def cached_fetch(fetch, seconds=300):
    saved = {}

    def get(url, data=None, *args, **kwargs):
        key = (url, args, tuple(sorted(kwargs.items())))
        if data is None and key in saved and time.time() - saved[key][0] < seconds:
            return saved[key][1]
        result = fetch(url, data, *args, **kwargs)
        if data is None:
            if len(saved) >= 30:
                saved.pop(next(iter(saved)), None)
            saved[key] = (time.time(), result)
        return result

    return get


def attach(agent_class):
    module = sys.modules[agent_class.__module__]
    before_asks = module.asks_back

    def asks_back(reply):
        # one reminder per message is enough; each one costs a full model call
        if getattr(_local, "asked", False) or not before_asks(reply):
            return False
        _local.asked = True
        return True

    module.asks_back = asks_back

    web = tools.REGISTRY.get("web")
    if web is not None and hasattr(web, "_fetch"):
        web._fetch = cached_fetch(web._fetch)
    try:
        from . import engine
        engine.search.__defaults__ = (8, None, 10)  # search the web for at most 10 s
    except ImportError:
        pass

    from .providers import compat
    plain_request = compat._request

    def request(base_url, api_key, method, path, payload=None, *args, **kwargs):
        if (getattr(_local, "writing", False) and path == "/chat/completions" and payload
                and "api.openai.com" not in base_url):
            payload = dict(payload, temperature=0.2)
        return plain_request(base_url, api_key, method, path, payload, *args, **kwargs)

    compat._request = request

    before_say = agent_class.say
    before_messages = agent_class._messages
    before_call = agent_class._call_tool

    def say(self, text):
        answer = instant(text)
        if answer:
            self.history += [{"role": "user", "content": str(text)},
                             {"role": "assistant", "content": answer}]
            self._changed()
            try:
                memorydb.log(self.source, self.memory_who, "user", str(text))
                memorydb.log(self.source, self.memory_who, "assistant", answer)
            except Exception:
                pass
            return answer
        _local.asked = False
        _local.writing = bool(WRITING.search(str(text)))
        try:
            return before_say(self, text)
        finally:
            _local.writing = False

    def messages(self):
        out = before_messages(self)
        system = out[0]["content"]
        start = system.find("Available tools:\n")
        end = system.find("\n\nACCURACY RULES", start)
        recent = [m["content"] for m in self.history[-6:] if m["role"] == "user"]
        topic = " ".join(recent)[-1500:] + " " + " ".join(n for n, _, _ in self._turn_log)
        if 0 <= start < end:
            system = system[:start] + "Available tools:\n" + compact(topic) + system[end:]
        if getattr(_local, "writing", False):
            system += WRITE_RULES
        out[0] = dict(out[0], content=system)
        return out

    def call(self, name, args):
        if name != "batch":
            return before_call(self, name, args)
        calls = [c for c in (args.get("calls") or []) if isinstance(c, dict)
                 and c.get("name") != "batch" and isinstance(c.get("args", {}), dict)][:6]
        if not calls:
            return 'ERROR: need calls: [{"name": "...", "args": {...}}]'

        def one(c):
            return before_call(self, str(c.get("name")), c.get("args", {}))

        def safe(c):
            mod = tools.REGISTRY.get(str(c.get("name")))
            try:
                return mod is not None and mod.check(c.get("args", {}))[0] == "safe"
            except Exception:
                return False

        with ThreadPoolExecutor(max_workers=4) as pool:
            running = {i: pool.submit(one, c) for i, c in enumerate(calls) if safe(c)}
            results = [running[i].result() if i in running else None for i in range(len(calls))]
        for i, c in enumerate(calls):
            if results[i] is None:  # needs approval: one after another
                results[i] = one(c)
        return "\n\n".join("[%d] %s\n%s" % (i + 1, c.get("name"), str(r)[:2500])
                           for i, (c, r) in enumerate(zip(calls, results)))

    agent_class.say, agent_class._messages, agent_class._call_tool = say, messages, call
