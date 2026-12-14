"""Terminal chat with the same Gateway rules as any messaging app.

Handy for testing: `python -m ava.gateway run console`. Approvals are asked
right in the terminal. The only user is "console" (this terminal)."""
import select
import sys

from ..core.channel import Channel, Incoming

NAME = "console"
DESCRIPTION = "chat with AVA in this terminal (for testing the gateway)"


class ConsoleChannel(Channel):
    name = "console"

    def __init__(self, stdin=None, stdout=None):
        Channel.__init__(self)
        self.stdin = stdin or sys.stdin
        self.stdout = stdout or sys.stdout

    def _ready(self, timeout):
        try:
            return bool(select.select([self.stdin], [], [], timeout)[0])
        except (ValueError, OSError, TypeError, AttributeError):
            return True  # not a real terminal (tests, pipes): just read

    def poll(self, timeout):
        if not self._ready(timeout):
            return []
        line = self.stdin.readline()
        if line == "":
            raise EOFError
        return [Incoming("console", "console", line.rstrip("\n"), "you")]

    def send(self, chat, text):
        self.stdout.write("AVA> %s\n" % text)
        self.stdout.flush()


def create(cfg):
    return ConsoleChannel()
