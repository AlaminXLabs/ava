"""Chat commands for the task queue, cameras and translation."""
import re

from . import camwatch, tasks, translate

JOB = re.compile(r"^\s*/?(?:কাজ|task)\s*[:：]\s*(.+)$", re.I | re.S)
LIST = re.compile(r"^\s*(?:/?tasks|কাজ(?:ের)? তালিকা|(?:কয়টা|কয়টা) (?:সাব ?এজেন্ট|sub ?agent|সহকারী)[^\n]{0,30})\s*[?।]*\s*$", re.I)
CANCEL = re.compile(r"^\s*কাজ বাতিল\s+([0-9০-৯]{1,6})\s*$")
CAM = re.compile(r"^\s*/?cam(?:\s+(.*?))?\s*$", re.I)
HELP = ("\nকাজ: ...  - আলাদা সহকারীকে দিন (একাধিক লাইন দিলে একাধিক কাজ)\n"
        "কাজ তালিকা  /  কাজ বাতিল 3\n"
        "অনুবাদ: ...  /  শব্দ apple = আপেল\n"
        "cam add নাম ঠিকানা | cam list | cam snap নাম | cam look নাম কী দেখলে জানাব | cam off নাম")
DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def handle(text):
    found = JOB.match(text)
    if found:
        jobs = [x.strip(" -*") for x in found.group(1).split("\n") if x.strip(" -*")][:10]
        if not jobs:
            return None
        numbers = [str(tasks.add(job)) for job in jobs]
        return ("%d টা কাজ নিলাম (নম্বর %s)। পাশাপাশি চলবে, শেষ হলে ফল জানাব। AVA বন্ধ থাকলে চালু হলে শুরু হবে।\n"
                "অনুমতি লাগে এমন ধাপ (মেসেজ পাঠানো, মোছা) এই কাজগুলোতে হবে না।" % (len(jobs), ", ".join(numbers)))
    if LIST.match(text):
        return tasks.listing()
    found = CANCEL.match(text)
    if found:
        return tasks.cancel(int(found.group(1).translate(DIGITS)))
    found = CAM.match(text)
    if found:
        return camwatch.command((found.group(1) or "").split())
    found = translate.WORD.match(text)
    if found:
        return translate.teach(found.group(1), found.group(2))
    found = translate.ASK.match(text)
    if found:
        return translate.translate(found.group(1))
    return None


def attach(Agent):
    plain_say = Agent.say

    def say(self, text):
        # only the owner's own chats (they can approve); helper jobs cannot add more jobs
        answer = handle(str(text)) if self.approver is not None else None
        return plain_say(self, text) if answer is None else answer

    try:
        from . import chatcmd
        if HELP not in chatcmd.HELP:
            chatcmd.HELP += HELP
    except ImportError:
        pass
    Agent.say = say
