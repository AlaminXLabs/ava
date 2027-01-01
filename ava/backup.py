"""When the cloud AI cannot answer, start the phone's model at once, say so, and go back later.

    python -m ava.backup          start the local model now and ask it one question
"""
import json
import re
import shutil
import sys
import threading
import time
import urllib.request


CREDIT = re.compile(r"credit|quota|insufficient|payment|billing|402|429|limit|401|403", re.I)
STATE = {"off_until": 0.0, "local": False, "broken_until": 0.0}
NOW = threading.local()
NOTES = []
TOOL_PROMPT = """You are Padma on the user's Android phone (Termux). Answer shortly in the user's language.
Only when you must LOOK at the phone, reply with just one line like:
<tool>{"name": "shell", "args": {"command": "ls ~"}}</tool>
<tool>{"name": "files", "args": {"action": "read", "path": "~/notes.txt"}}</tool>
After TOOL RESULT, explain the result. Otherwise just answer. Never invent results."""
REFUSED = ("এই কাজটা লোকাল মডেল দিয়ে চালাই না, সে শুধু দেখা ও পড়ার কাজ করতে পারে। "
           "ক্লাউড AI ফিরলে আবার বলুন।")


def say(line):
    """Show a line in the chat that is being answered (and in the Termux log)."""
    print("[local] " + line, flush=True)
    report = getattr(NOW, "report", None)
    if report:
        try:
            report("!! " + line)
        except Exception as error:      # a failed notice must not stop the answer
            if type(error).__name__ == "StopTask":
                raise


def title():
    s = localllm.state()
    return str(s.get("title") or s.get("file") or "local")


def why():
    if not shutil.which("llama-server"):
        return "llama-server নেই। Termux-এ: pkg install llama-cpp"
    try:
        log = (localllm.DIR / "server.log").read_text(errors="replace")
    except OSError:
        return "কোনো লোকাল মডেল ইনস্টল নেই।"
    if "exit code -9" in log:
        return "RAM কম, Android মডেল বন্ধ করে দিয়েছে। অন্য অ্যাপ বন্ধ করুন বা ছোট মডেল নিন।"
    return "মডেল চালু হয়নি। ~/.ava/models/server.log দেখুন।"


def candidates():
    """The chosen model first, then other installed ones that fit a small phone."""
    chosen = localllm.state().get("file")
    others = sorted((p for p in localllm.DIR.glob("*.gguf")
                     if p.name != chosen and p.stat().st_size < 1100000000),
                    key=lambda p: -p.stat().st_size)
    first = [chosen] if chosen and (localllm.DIR / chosen).is_file() else []
    return first + [p.name for p in others]


def connect():
    """Make sure a local model is running. -> True when it answers."""
    if localllm.healthy() and localllm.state().get("running"):
        return True
    if time.time() < STATE["broken_until"]:
        return False
    names = candidates()
    if names and shutil.which("llama-server"):
        say("লোকাল মডেল চালু হচ্ছে, একটু অপেক্ষা করুন...")
        old = localllm.state()
        for name in names:
            label = old.get("title") if name == old.get("file") else name[:-5]
            localllm.save(file=name, title=label)
            if localllm.start():
                say("লোকাল মডেল রান হয়েছে এবং এজেন্টের সাথে কানেক্ট হয়েছে: " + title())
                return True
        localllm.save(file=old.get("file"), title=old.get("title"))
    STATE["broken_until"] = time.time() + 300
    return False


def ask_with_tools(messages):
    out = []
    for m in [m for m in messages if m["role"] != "system"][-5:]:
        text = str(m["content"])[:1200]
        if out and out[-1]["role"] == m["role"]:
            out[-1]["content"] += "\n" + text
        else:
            out.append({"role": m["role"], "content": text})
    while out and out[0]["role"] != "user":
        out.pop(0)
    if not out:
        out = [{"role": "user", "content": "hello"}]
    out[0] = {"role": "user", "content": TOOL_PROMPT + "\n\n" + out[0]["content"]}
    if "qwen3" in str(localllm.state().get("file")).lower():
        out[-1] = dict(out[-1], content=out[-1]["content"] + " /no_think")
    req = urllib.request.Request(
        localllm.URL + "/v1/chat/completions",
        data=json.dumps({"messages": out, "max_tokens": 512, "temperature": 0.2}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        reply = json.loads(r.read().decode())["choices"][0]["message"]["content"] or ""
    return re.sub(r"(?s)<think>.*?</think>", "", reply).strip()


def results_so_far(messages):
    count = 0
    for m in reversed(messages):
        if m["role"] != "user":
            continue
        if not str(m["content"]).startswith("TOOL RESULT:"):
            break
        count += 1
    return count


def allowed(reply, messages):
    """A small model may only use actions that AVA itself rates as safe (looking, reading)."""
    from . import tools
    from .core.agent import parse_tool_call
    name, args, error = parse_tool_call(reply)
    if name is None and error is None:
        return reply
    if error or name not in ("shell", "files") or results_so_far(messages) >= 3:
        return REFUSED
    text = json.dumps(args)
    if ".ava" in text or ".ssh" in text or name not in tools.REGISTRY:
        return REFUSED
    if tools.REGISTRY[name].check(args)[0] != "safe":
        return REFUSED
    return reply


def answer(messages):
    """-> the local model's reply, or None."""
    if not connect():
        return None
    system = messages[0]["content"] if messages and messages[0]["role"] == "system" else ""
    try:
        if "<tool>" in system:
            return allowed(ask_with_tools(messages), messages) or "উত্তর তৈরি করতে পারিনি।"
        return localllm.chat(messages).replace("📱 ", "", 1)
    except (OSError, ValueError, KeyError, IndexError):
        return None


def marked(reply):
    """Add the notices and the 'local model' label to answers the user will read."""
    if "<tool>" in reply:
        return reply
    head = "[লোকাল মডেল ব্যবহার হচ্ছে: %s]" % title()
    notes, NOTES[:] = list(NOTES), []
    return "\n".join([head] + notes) + "\n\n" + reply


def attach(pool):
    plain = pool.chat

    def chat(cfg, messages, notify=None):
        mode = localllm.state().get("mode", "auto")
        if mode not in ("auto", "local"):
            return plain(cfg, messages, notify)
        if mode == "local":
            reply = answer(messages)
            if reply:
                return marked(reply)
        elif time.time() < STATE["off_until"]:      # cloud failed a moment ago
            reply = answer(messages)
            if reply:
                return marked(reply)
        try:
            reply = pool._cloud_chat(cfg, messages, notify)
        except orr.ProviderError as error:
            if not STATE["local"]:
                say("ক্লাউড AI কাজ করছে না বা ক্রেডিট শেষ, লোকাল মডেলে যাচ্ছি।")
            local = answer(messages)
            if local is None:
                raise orr.ProviderError("%s | %s" % (str(error)[:200], why()))
            STATE["off_until"] = time.time() + (1800 if CREDIT.search(str(error)) else 120)
            STATE["local"] = True
            return marked(local)
        STATE["off_until"] = 0.0
        if STATE["local"] and "<tool>" not in reply:
            STATE["local"] = False
            reply = "[ক্লাউড AI আবার কানেক্ট হয়েছে, কাজ করছে]\n\n" + reply
        return reply

    pool.chat = chat


def attach_agent(Agent):
    plain = Agent._chat

    def _chat(self, *args, **kwargs):
        before = getattr(NOW, "report", None)
        NOW.report = self.on_event
        try:
            return plain(self, *args, **kwargs)
        finally:
            NOW.report = before

    Agent._chat = _chat


# NO_CIRCLE: imported after the hooks above exist
from . import localllm
from .providers import openrouter as orr


def main():
    if not candidates():
        print("কোনো লোকাল মডেল ইনস্টল নেই। আগে চালান: python -m ava.localauto")
        return 1
    STATE["broken_until"] = 0.0
    if not connect():
        print(why())
        return 1
    print("কানেক্ট হয়েছে: %s" % title())
    reply = answer([{"role": "user", "content": "Say hello in one short sentence."}])
    if not reply:
        print("মডেল চালু, কিন্তু উত্তর দিল না।")
        return 1
    print("উত্তর: %s\nকাজ করছে।" % reply)
    return 0


if __name__ == "__main__":
    sys.exit(main())
