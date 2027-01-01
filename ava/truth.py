"""Keeps AVA's answers honest and its new tools tested.

It checks facts it can check (what tools really ran). It cannot make a model never be wrong.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading

NOW = threading.local()
RULES = """

HONESTY AND QUALITY RULES (these come before being agreeable):
- Say something was done only when a TOOL RESULT in this task shows it. "queued" is not "delivered".
- You cannot see whether a person is online or has read a message. Never offer to watch for that.
- You cannot speak first later unless a tool result shows a scheduled job. Never promise updates.
- If you cannot do something, say so plainly and why. Do not guess numbers, news, or progress.
- When asked to send news or text, put the full text in the message itself and show it to the owner.
- A message to a phone number goes by WhatsApp (wa_contact). Use SMS only if the user says SMS.
- If no tool or skill fits, create one with maketool, with tests; if it fails, fix it and test again."""
BROKEN = re.compile(r"<\|(?:open|close|sep|tool_call|tool▁|im_start|im_end)[^>]*\|?>|<tool_call>")
BROKEN_REPLY = "মডেল টুল ডাকার লেখাটা ভেঙে পাঠিয়েছে, তাই কাজটা করা হয়নি। আবার বলুন।"
COUNT = re.compile(r"(কয়টা|কয়টি|কতগুলো|কত ?গুলো|কতটি|মোট|সংখ্যা|how many)[\s\S]{0,60}(tool|টুল|skill|স্কিল)|"
                   r"(tool|টুল|skill|স্কিল)[\s\S]{0,40}(কয়টা|কয়টি|কতগুলো|কত ?গুলো|কতটি|সংখ্যা|how many)", re.I)
PROMISE = re.compile(r"নজর রাখ|অপেক্ষা করছি|অপেক্ষা করব|সাথে সাথে[^।\n]{0,40}জানা|অনলাইনে (এলে|আসলে)|"
                     r"হলে[^।\n]{0,30}(পাঠিয়ে দেব|জানিয়ে দেব|প্রদান করব)|I(?:'ll| will) (?:let you know|notify|keep)")
SENT = re.compile(r"পাঠানো হয়েছে|পাঠিয়েছি|পাঠিয়ে দিয়েছি|(?:has|have) been sent|I(?:'ve| have) sent")
NOTE_PROMISE = ("সত্যি কথা: কে অনলাইনে আছে বা মেসেজ দেখেছে কিনা আমি দেখতে পাই না, আর নিজে থেকে পরে "
                "খবর দেওয়ার কোনো কাজ এখন সেট করিনি। কেউ WhatsApp-এ উত্তর দিলে শুধু সেটা আপনাকে দেখানো হয়।")
NOTE_QUEUED = ("যাচাই: মেসেজ পাঠানোর সারিতে গেছে। WhatsApp চালু থাকলে যাবে; পৌঁছেছে বা পড়েছে কিনা জানি না।")
NOTE_NOTHING = "যাচাই: এই উত্তরে কোনো টুল চলেনি, তাই এখন কিছু পাঠানো বা করা হয়নি।"
NOTE_APK = ("যাচাই: APK-র লিংক বা ভুল শুধু Telegram-এ যায়, এই চ্যাটে না। বিল্ড শেষ হওয়ার আগে AVA "
            "রিস্টার্ট হলে খবর আসবে না।")


def clean(reply):
    found = BROKEN.search(reply)
    return reply[:found.start()].strip() if found else reply


def counts():
    from . import tools
    tools.REGISTRY.refresh()
    total = len(tools.REGISTRY)
    try:
        from .tools import skills
        learned = len(skills.index())
    except Exception:
        learned = 0
    own = len(list(tools.USER_DIR.glob("*.py"))) if tools.USER_DIR.is_dir() else 0
    return ("এখন আমার টুল %d টি (এর মধ্যে নিজে বানানো %d টি) আর স্কিল %d টি। "
            "এটা এইমাত্র গুনে বলছি।" % (total, own, learned))


def checked(result, log):
    """Add a short correction when the answer says more than the tools show."""
    used = {name for name, _, _ in log}
    good = [r for _, _, r in log if not str(r).startswith(("ERROR", "DENIED"))]
    notes = []
    if SENT.search(result):
        if not log:
            notes.append(NOTE_NOTHING)
        elif any("queued for" in str(r) for r in good):
            notes.append(NOTE_QUEUED)
        elif not good:
            notes.append("যাচাই: টুল ব্যর্থ হয়েছে, কাজটা হয়নি।")
    if "apkbuild" in used:
        notes.append(NOTE_APK)
    elif PROMISE.search(result) and not used & {"schedule", "cron"}:
        notes.append(NOTE_PROMISE)
    return result + "".join("\n\n" + n for n in notes)


# ------------------------------------------------------------------ tool tests
RUNNER = """
import json, sys
spec = json.load(sys.stdin)
space = {"__name__": "tool_under_test"}
exec(compile(spec["code"], "tool", "exec"), space)
for number, case in enumerate(spec["tests"], 1):
    out = str(space["run"](dict(case["args"]), cwd="."))
    if str(case["expect"]) not in out or (out.startswith("ERROR") and not str(case["expect"]).startswith("ERROR")):
        print("test %d failed: args=%s expected %r got %r" % (number, case["args"], case["expect"], out[:300]))
        sys.exit(1)
print("passed")
"""


def good_tests(tests):
    return (isinstance(tests, list) and tests and all(
        isinstance(t, dict) and isinstance(t.get("args"), dict) and len(str(t.get("expect", ""))) > 0
        for t in tests))


def prove(code, tests):
    """Run the new tool on its tests in a throw-away folder. -> "" or what went wrong."""
    from .core import codescan
    verdict, found = codescan.scan(code)
    if verdict == "block":
        return "safety scan blocked it: " + "; ".join("line %s %s" % (f.line, f.rule) for f in found[:3])
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ, HOME=folder, AVA_HOME=folder)
        try:
            done = subprocess.run([sys.executable, "-I", "-c", RUNNER], cwd=folder, env=env,
                                  input=json.dumps({"code": code, "tests": tests}).encode(),
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        except subprocess.TimeoutExpired:
            return "the test took more than 30 seconds"
    out = done.stdout.decode("utf-8", "replace").strip()
    return "" if done.returncode == 0 and out.endswith("passed") else out[-600:]


def attach_maketool(maketool):
    plain = maketool.run

    def run(args, cwd=None):
        if not getattr(NOW, "agent", False) or str(args.get("action", "")) != "create":
            return plain(args, cwd)
        name = re.sub(r"[- ]", "_", str(args.get("name", "")).strip().lower())
        saved = maketool.DIR / (name + ".tests.json")
        tests = args.get("tests")
        if not good_tests(tests):
            return ('ERROR: not approved, it has no tests. Send "tests": [{"args": {...}, "expect": '
                    '"text that must appear in the result"}] with at least one real case.')
        try:
            old = json.loads(saved.read_text()) if maketool.SLUG.match(name) else []
        except (OSError, ValueError):
            old = []
        every = tests + [t for t in old if t not in tests]     # a new version must still pass the old ones
        problem = prove(str(args.get("code", "")), every)
        if problem:
            return "ERROR: not approved, the test failed. Fix the code and create it again. " + problem
        result = plain(args, cwd)
        if not result.startswith("ERROR"):
            saved.write_text(json.dumps(every[:20], ensure_ascii=False))
            result += " (passed %d test(s))" % len(every)
        return result

    maketool.run = run
    maketool.DESCRIPTION += (' "create" also needs "tests": [{"args": {...}, "expect": "text in the '
                             'result"}]; the tool is kept only if every test passes.')


# ------------------------------------------------------------------ the agent
def attach(Agent):
    plain_chat, plain_messages = Agent._chat, Agent._messages
    plain_say, plain_call = Agent.say, Agent._call_tool

    def _messages(self):
        out = plain_messages(self)
        out[0] = dict(out[0], content=out[0]["content"] + RULES)
        return out

    def _chat(self, messages):
        reply = plain_chat(self, messages)
        if not BROKEN.search(reply):
            return reply
        again = [dict(m) for m in messages]
        again[-1]["content"] += ("\n\n(Your last reply was broken. Answer in plain text, or call one tool "
                                 'exactly as <tool>{"name": "...", "args": {...}}</tool>.)')
        reply = plain_chat(self, again)
        return clean(reply) or BROKEN_REPLY if BROKEN.search(reply) else reply

    def _call_tool(self, name, args):
        before = getattr(NOW, "agent", False)
        NOW.agent = True
        try:
            return plain_call(self, name, args)
        finally:
            NOW.agent = before

    def say(self, text):
        if COUNT.search(str(text)) and len(str(text)) < 200:
            answer = counts()
            self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": answer}]
            self._changed()
            return answer
        self._turn_log = []
        result = plain_say(self, text)
        final = checked(result, self._turn_log)
        if final != result and self.history and self.history[-1]["role"] == "assistant":
            self.history[-1] = dict(self.history[-1], content=final)
            self._changed()
        return final

    Agent._messages, Agent._chat, Agent._call_tool, Agent.say = _messages, _chat, _call_tool, say
