"""Gives the agent the date, and answers time, timer and update questions without a model."""
import re

from . import reminders

CLOCK = re.compile(r"^.{0,25}(কয়টা বাজে|সময় কত|কত বাজে|আজ কত তারিখ|আজকের তারিখ|আজ কি বার|"
                   r"what time|today'?s date).{0,15}$", re.I)
TIMER = re.compile(r"(\d+)\s*(সেকেন্ড|মিনিট|ঘণ্টা|ঘন্টা|minutes?|min|hours?)\s*(পর(?!\s*পর)|পরে|later|এর টাইমার|টাইমার|timer)")
TIMER_WORD = re.compile(r"টাইমার|অ্যালার্ম|এলার্ম|মনে করি|মনে করা|remind|timer|alarm", re.I)
UPDATE = re.compile(r"(তিনজন|দুইজন|২ ?জন|৩ ?জন|তাদের|ওদের|উনাদের)[^\n]{0,30}(আপডেট|রিপ্লাই|উত্তর|খবর)")


def direct(text):
    """-> a ready answer, or None."""
    t = str(text).translate(reminders.DIGITS).strip()
    if len(t) > 160:
        return None
    if CLOCK.match(str(text).strip()):
        return reminders.now_text()
    found = TIMER.search(t)
    if found and TIMER_WORD.search(t):
        number, unit = int(found.group(1)), found.group(2)
        minutes = number / 60.0 if unit == "সেকেন্ড" else number * 60 if unit.startswith(("ঘ", "hour")) else number
        return reminders.add_timer(t, minutes=max(1, minutes))
    if UPDATE.search(t):
        from .tools import wa_updates
        return wa_updates.run({})
    return None


def attach(Agent):
    plain_say, plain_messages = Agent.say, Agent._messages

    def say(self, text):
        answer = direct(text)
        if answer is None:
            return plain_say(self, text)
        self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": answer}]
        self._changed()
        return answer

    def _messages(self):
        out = plain_messages(self)
        out[0] = dict(out[0], content=out[0]["content"] + reminders.date_note())
        return out

    Agent.say, Agent._messages = say, _messages
