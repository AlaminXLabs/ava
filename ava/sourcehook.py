"""Source upload asked for in ordinary words, always confirmed by the owner."""
import os
import re
import time

END = r"\s*[।.!?]*\s*$"
UPLOAD = re.compile(r"^\s*(?:(?:আভার |ava )?(?:সোর্স(?: কোড)?|কোড|source(?: code)?)\s*(?:গিটহাবে )?"
                    r"(?:আপলোড|পুশ|upload|push)(?: করো| কর| করে দাও)?|publish|পাবলিশ(?: করো)?)" + END, re.I)
LIST = re.compile(r"^\s*(?:আপলোড(?: করা| হওয়া)? (?:কোড )?(?:ফাইল|তালিকা|লিস্ট)(?:গুলো)?|সোর্স (?:ফাইল|তালিকা))"
                  r"(?: দেখাও)?" + END, re.I)
REPO = re.compile(r"^\s*(?:সোর্স রিপো(?:জিটরি)?|source repo)\s*[:=]?\s*(\S+)\s*$", re.I)
GIT = re.compile(r"^\s*(?:গিট|git)(?: ?rebase| রিবেস)? (?:ঠিক করো|fix)" + END, re.I)
YES = re.compile(r"^\s*(?:(?:হ্যাঁ|হ্যা|হা|yes)[, ]*(?:পাঠাও|আপলোড করো)?|publish yes)" + END, re.I)
PENDING = {}


def handle(text):
    from . import source
    if UPLOAD.match(text):
        answer = source.plan()
        if "publish yes" in answer:
            PENDING["upload"] = time.time()
        return answer
    if LIST.match(text):
        return source.uploaded()
    if GIT.match(text):
        return source.fix_git()
    found = REPO.match(text)
    if found:
        return source.set_repo(found.group(1))
    return None


def attach(Agent):
    plain_say = Agent.say

    def say(self, text):
        t = str(text).strip()
        if self.approver is None or os.environ.get("AVA_TASK"):
            return plain_say(self, text)
        asked = PENDING.pop("upload", None)
        if asked and YES.match(t) and time.time() - asked < 900:
            from . import source
            answer = source.upload()
        else:
            answer = handle(t)
        if answer is None:
            return plain_say(self, text)
        self.history += [{"role": "user", "content": t}, {"role": "assistant", "content": answer}]
        self._changed()
        return answer

    Agent.say = say


def around_accounts(releasehook, lessons):
    """Say what a new token can do, and keep learned data out of the source repository."""
    plain_add, plain_backup = releasehook.add_account, lessons.backup

    def add_account(text):
        from . import source
        answer = plain_add(text)
        if "যোগ হয়েছে।" not in answer:
            return answer
        token = releasehook.TOKEN.search(text).group(0)
        return answer + "\n" + source.token_report(token) + "\nসোর্স রিপো: " + source.repo()

    def backup(account, name, *args, **kwargs):
        from . import accounts, source
        if "%s/%s" % (accounts.get(account).get("login"), name) == source.repo():
            raise ValueError("সোর্স রিপোতে সোর্স ছাড়া কিছু রাখা হয় না; অন্য রিপোর নাম দিন")
        return plain_backup(account, name, *args, **kwargs)

    releasehook.add_account, lessons.backup = add_account, backup
