"""Answers "any update?" and "install the update" without a model."""
import re

ASK = re.compile(r"^.{0,20}(আপডেট (আছে|এসেছে|কি কি|আছে কি)|কোনো আপডেট|any updates?|check updates?)[^\n]{0,10}$", re.I)
INSTALL = re.compile(r"^\s*(আপডেট (টা |গুলো |সব )?ইনস্টল (করো|কর|করুন|করে দাও)|install (the )?updates?)\s*[।.!]?\s*$", re.I)


def attach(Agent):
    plain_say = Agent.say

    def say(self, text):
        t = str(text).strip()
        if INSTALL.match(t):
            from . import updates
            answer = updates.listing() if not updates.waiting() else self._call_tool("updates", {"action": "install"})
        elif ASK.match(t):
            from . import updates
            answer = updates.listing()
        else:
            return plain_say(self, text)
        self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": answer}]
        self._changed()
        return answer

    Agent.say = say
