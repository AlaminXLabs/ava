"""Updates and GitHub accounts asked for in ordinary words."""
import os
import sys
import re
import time

END = r"\s*[।.!?]*\s*$"
INSTALL = re.compile(r"^\s*(?:নতুন )?আপডেট(?:টা| টা| গুলো)?\s*(?:ইনস্টল\s*)?(?:করো|কর|করুন|করে দাও|নাও|নিয়ে নাও)" + END
                     + r"|^\s*(?:install (?:the )?update|update (?:now|yourself))" + END, re.I)
LOOK = re.compile(r"^\s*(?:কোনো |নতুন )?আপডেট\s*(?:আছে(?: কি| নাকি)?|আছে কিনা|দেখো|চেক করো)" + END, re.I)
PUBLISH = re.compile(r"^\s*(?:(?:এই |নতুন )?আপডেট(?:টা| টা)?\s*(?:সবাইকে|সবার কাছে|গিটহাবে|github ?এ)\s*"
                     r"(?:পাঠাও|পাঠিয়ে দাও|দাও|দিয়ে দাও|তোলো|তুলে দাও)|(?:গিটহাবে|সবাইকে) (?:এই |নতুন )?আপডেট(?:টা)?\s*"
                     r"(?:পাঠাও|পাঠিয়ে দাও|দাও|দিয়ে দাও|তোলো))" + END, re.I)
YES = re.compile(r"^\s*(?:হ্যাঁ|হ্যা|হা|yes)[, ]*(?:পাঠাও|দাও|send)?" + END, re.I)
TOKEN = re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}")
PENDING = {}


def add_account(text):
    from . import accounts
    from .providers import github as gh
    token = TOKEN.search(text).group(0)
    try:
        login = str(gh.whoami(token).get("login", ""))
        name = re.sub(r"[^A-Za-z0-9_-]", "", login)[:30] or "github"
        accounts.add(name, token)
    except Exception as error:
        return "যোগ হয়নি: %s" % str(error).replace(token, "***")[:200]
    return ("GitHub অ্যাকাউন্ট '%s' যোগ হয়েছে।\nএখনই টোকেনওয়ালা মেসেজটা চ্যাট থেকে মুছে দিন।" % name)


def handle(text, confirmed=False):
    """-> the reply, or None when the message is not about this."""
    from . import release, updates
    if TOKEN.search(text) and re.search(r"গিটহাব|github", text, re.I):
        return add_account(text)
    if INSTALL.match(text):
        return release.install(updates)
    if LOOK.match(text):
        if updates.waiting():
            return updates.listing()
        item = release.latest()
        if item and release.newer(item["version"]):
            return "নতুন ভার্সন %s আছে। ইনস্টল করতে বলুন: আপডেট করো" % item["version"]
        return "আপনার AVA-তে সবচেয়ে নতুন আপডেটই আছে (%s)।" % release.version.NUMBER
    if PUBLISH.match(text):
        found = release.candidate(updates)
        if not found:
            return "Download ফোল্ডারে পাঠানোর মতো কোনো আপডেট ফাইল নেই।"
        if confirmed:
            return release.publish(*found)
        PENDING["publish"] = (found, time.time())
        return ("%s (ভার্সন %s) GitHub-এ সবার জন্য প্রকাশ হবে; যে কেউ দেখতে পারবে।\n"
                "পাঠাতে বলুন: হ্যাঁ পাঠাও" % (found[0].name, found[1]))
    return None


def attach(Agent):
    plain_say = Agent.say

    def say(self, text):
        t = str(text).strip()
        # only a real owner chat (one that can ask for approval), never a helper or a contact
        if self.approver is None or os.environ.get("AVA_TASK"):
            return plain_say(self, text)
        waiting = PENDING.pop("publish", None)
        if waiting and YES.match(t) and time.time() - waiting[1] < 600:
            from . import release
            answer = release.publish(*waiting[0])
        else:
            answer = handle(t)
        if answer is None:
            return plain_say(self, text)
        if not TOKEN.search(t):     # a token must never reach the history or a model
            self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": answer}]
            self._changed()
        return answer

    Agent.say = say


# SOURCE_ACCOUNT
from . import lessons as _lessons, sourcehook as _sourcehook
_sourcehook.around_accounts(sys.modules[__name__], _lessons)
