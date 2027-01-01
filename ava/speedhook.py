"""Chat commands: speed check and quick search."""
import re

from . import speed

CHECK = re.compile(r"^\s*/?(?:গতি|speed)(?:\s+(?:দেখাও|কত))?\s*[?।!]*\s*$", re.I)
FASTER = re.compile(r"^\s*(?:গতি বাড়াও|গতি বাড়াও|দ্রুত মোড|fast mode)\s*(?:চালু|on)?\s*[।!]*\s*$", re.I)
NORMAL = re.compile(r"^\s*(?:গতি স্বাভাবিক|দ্রুত মোড বন্ধ|fast mode off)\s*(?:করো)?\s*[।!]*\s*$", re.I)
SEARCH = re.compile(r"^\s*/?(?:খোঁজ|search)\s*[:：]\s*(.+)$", re.I | re.S)
HELP = ("\nগতি  - কোন মডেল কত দ্রুত  |  গতি বাড়াও  |  গতি স্বাভাবিক\n"
        "খোঁজ: ...  - কয়েকটা পেজ একসাথে পড়ে দেখানো")


def handle(text):
    if CHECK.match(text):
        return speed.report()
    if FASTER.match(text):
        speed.set_fast(True)
        return speed.report() + "\nদ্রুত মডেল সবসময় সবচেয়ে ভালো উত্তর দেয় না। ফেরাতে লিখুন: গতি স্বাভাবিক"
    if NORMAL.match(text):
        speed.set_fast(False)
        return "আগের নিয়মে ফিরলাম।"
    found = SEARCH.match(text)
    if found:
        from .tools import my_research
        return my_research.run({"query": found.group(1)})
    return None


def attach(Agent):
    plain_say = Agent.say

    def say(self, text):
        answer = handle(str(text)) if self.approver is not None else None
        return plain_say(self, text) if answer is None else answer

    try:
        from . import chatcmd
        if HELP not in chatcmd.HELP:
            chatcmd.HELP += HELP
    except ImportError:
        pass
    Agent.say = say
