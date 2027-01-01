"""The strong cloud AI writes examples on a topic you need; they go into the library,
so every model (cloud or local) sees the matching ones later.

Run:  cd ~/ava && python -m ava.study "Android Java button and list"
"""
import ast
import re
import sys

from . import config, library
from .providers import pool

ASK = ("Write %d short, correct, self-contained examples about: %s\n"
       "They will teach a small model, so keep each one simple and complete. Format of every example:\n"
       "TASK: one line saying what is wanted (in Bengali and English)\n"
       "```language\ncode or answer\n```\nNo other text. Never put keys, passwords or personal data.")
BLOCK = re.compile(r"TASK:\s*(.+?)\n\s*```(\w*)\n(.*?)```", re.S)


def keep_good(text):
    """Drop examples whose Python does not even parse."""
    good, bad = [], 0
    for task, language, code in BLOCK.findall(text):
        if language.lower() in ("python", "py"):
            try:
                ast.parse(code)
            except (SyntaxError, ValueError):
                bad += 1
                continue
        good.append("TASK: %s\n%s" % (task.strip(), code.rstrip()))
    return good, bad


def study(topic, count=8):
    topic = str(topic).strip()[:200]
    if not topic:
        return "কোন বিষয়ে শিখবে লিখুন।"
    reply = pool._cloud_chat(config.load(), [{"role": "user", "content": ASK % (min(int(count), 15), topic)}])
    good, bad = keep_good(str(reply))
    if not good:
        return "ব্যবহার করার মতো উদাহরণ আসেনি, আবার চেষ্টা করুন।"
    folder = library.INBOX / "study"
    folder.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^\w\u0980-\u09ff]+", "_", topic)[:50].strip("_") or "topic"
    path = folder / (name + ".md")
    old = path.read_text() + "\n\n" if path.exists() else ""
    path.write_text(old + "\n\n".join(good) + "\n")
    result = library.add(str(path))
    return ("%s\n%d টা উদাহরণ যোগ হলো, %d টা ভুল Python বাদ। এগুলো AI-এর লেখা, চালিয়ে যাচাই করা হয়নি।\n"
            "ফাইল: %s" % (result, len(good), bad, path))


if __name__ == "__main__":
    try:
        print(study(" ".join(sys.argv[1:])))
    except Exception as error:
        print("Failed:", error)
