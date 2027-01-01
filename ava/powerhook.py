"""Connects lessons, real delivery reports, the version and account messages to the agent."""
import re

from . import lessons, names, version

VERSION = re.compile(r"^\s*(?:(?:তোমার|আপনার|আভার|ava|your)\s+)?(?:version|ভার্সন)(?:\s*(?:কত|নাম্বার|number|কি|কী|নাম))*\s*[?।!]*\s*$", re.I)
ADD = re.compile(r"^\s*/?ghadd\s+([A-Za-z0-9_-]{1,30})\s+(\S{20,})\s*(.*)$", re.I | re.S)
LEARNED = re.compile(r"^\s*(?:/lessons|কি শিখলে|কী শিখলে|কি শিখেছ|কী শিখেছ)\s*[?।!]*\s*$")


def direct(text):
    """Answered without the model, so a token never reaches any AI service or the history."""
    found = ADD.match(text)
    if found:
        from . import accounts
        name, token, role = found.groups()
        try:
            login = accounts.add(name, token, role)
        except Exception as error:
            return "যোগ হয়নি: %s" % str(error).replace(token, "***")[:200]
        return ("'%s' যোগ হয়েছে (GitHub: %s)।\nএখনই এই চ্যাট থেকে টোকেনওয়ালা মেসেজটা মুছে দিন, "
                "মেসেজিং অ্যাপে সেটা থেকে যায়।" % (name, login))
    found_name = names.handle(text)
    if found_name is not None:
        return found_name
    from . import chatcmd
    answer = chatcmd.handle(text)
    if answer is not None:
        return answer
    if VERSION.match(text):
        return version.FULL
    if LEARNED.match(text):
        return lessons.report()
    return None


def attach(Agent):
    plain_say, plain_call, plain_messages = Agent.say, Agent._call_tool, Agent._messages

    def _call_tool(self, name, args):
        result = plain_call(self, name, args)
        try:
            lessons.record(name, args, result)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        return result

    def _messages(self):
        messages = plain_messages(self)
        try:
            messages[0] = dict(messages[0], content=messages[0]["content"] + names.prompt() + lessons.advice())
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            pass
        return messages

    def say(self, text):
        found = direct(str(text))
        if found is not None:
            return found
        try:
            from . import wadelivery
            wadelivery.NOW.lines = []
        except ImportError:
            wadelivery = None
        reply = plain_say(self, text)
        lines = getattr(wadelivery.NOW, "lines", []) if wadelivery else []
        if lines:
            reply = str(reply) + "\n\nআসল ফল:\n" + "\n".join(lines)
        # only in a real owner chat (one that can ask for approval), not in helpers or one-shot tasks
        if self.approver is not None:
            question = names.question_once()
            if question:
                reply = str(reply) + "\n\n" + question
        lessons.maybe_backup()
        return reply

    Agent.say, Agent._call_tool, Agent._messages = say, _call_tool, _messages
