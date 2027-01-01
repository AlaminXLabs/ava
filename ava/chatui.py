"""A nicer terminal chat for `ava chat`."""
import itertools
import os
import re
import shutil
import sys
import textwrap
import threading
import time

from . import config, localllm
from .providers import openrouter as orr

COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
HELP = (("/help", "সাহায্য"), ("/tools", "টুলের সংখ্যা"), ("/model", "এখন কোন মডেল"),
        ("/models", "নতুন লোকাল মডেল"), ("/time", "সময় ও নির্ধারিত কাজ"), ("/lang bn|en", "ভাষা"),
        ("/clear", "আগের কথা মুছুন"), ("/exit", "বের হন"))


def paint(code, text):
    return "\033[%sm%s\033[0m" % (code, text) if COLOR else text


def width():
    return max(30, min(shutil.get_terminal_size((60, 24)).columns, 100))


def box(lines):
    """A frame around plain ASCII lines."""
    w = min(width() - 2, max(len(x) for x in lines) + 4)
    print(paint("36", "╭" + "─" * (w - 2) + "╮"))
    for line in lines:
        print(paint("36", "│ ") + line[:w - 4].ljust(w - 4) + paint("36", " │"))
    print(paint("36", "╰" + "─" * (w - 2) + "╯"))


def model_name(agent):
    try:
        from .intelligence import router
        last = router.load().get("last") or {}
        if last.get("model"):
            return str(last["model"])
    except ImportError:
        pass
    return str(agent.model or "auto")


def show(reply):
    """The answer with a coloured bar; code blocks in another colour, not re-wrapped."""
    print("\n" + paint("1;32", "AVA") + paint("90", "  " + time.strftime("%H:%M")))
    code = False
    for line in str(reply).split("\n"):
        if line.strip().startswith("```"):
            code = not code
            print(paint("90", "│ " + ("┄" * 12)))
            continue
        if code:
            print(paint("90", "│ ") + paint("33", line))
            continue
        line = re.sub(r"\*\*(.+?)\*\*", lambda m: paint("1", m.group(1)), line)
        line = re.sub(r"^#{1,4}\s*(.+)", lambda m: paint("1;36", m.group(1)), line)
        for part in textwrap.wrap(line, width() - 3, replace_whitespace=False) or [""]:
            print(paint("32", "│ ") + part)


class Spinner(object):
    def __init__(self):
        self.stop_flag, self.thread, self.began = threading.Event(), None, 0.0

    def start(self):
        if not COLOR or self.thread:
            return
        self.stop_flag.clear()
        self.thread = threading.Thread(target=self._turn, daemon=True)
        self.thread.start()

    def _turn(self):
        for mark in itertools.cycle("⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"):
            if self.stop_flag.wait(0.1):
                return
            sys.stdout.write("\r\033[K" + paint("36", "%s ভাবছি %ds" % (mark, time.time() - self.began)))
            sys.stdout.flush()

    def stop(self):
        if self.thread:
            self.stop_flag.set()
            self.thread.join()
            self.thread = None
            sys.stdout.write("\r\033[K")
            sys.stdout.flush()


def wire(agent, spin):
    """Tool steps and approval questions must not be drawn over by the spinner."""
    ask = agent.approver

    def event(msg):
        running = spin.thread is not None
        spin.stop()
        mark = paint("31", "  x ") if msg.startswith("!!") else paint("35", "  > ")
        print(mark + paint("90", msg.lstrip("!-> ")[:width() * 2]))
        if running:
            spin.start()

    def approve(*args):
        spin.stop()
        try:
            return ask(*args)
        finally:
            spin.start()

    agent.on_event = event
    if ask:
        agent.approver = approve


def command(text, agent, cfg):
    """-> True when the line was a command."""
    word, _, rest = text.partition(" ")
    if word == "/help":
        for name, what in HELP:
            print("  " + paint("36", name.ljust(14)) + what)
    elif word == "/clear":
        agent.clear()
        print("আগের কথা মুছলাম।")
    elif word == "/model":
        print("ক্লাউড: %s\nলোকাল: %s" % (model_name(agent),
              localllm.state().get("title") or "ইনস্টল নেই"))
    elif word == "/models":
        from . import modelstore
        modelstore.main([])
    elif word == "/tools":
        from . import tools
        tools.REGISTRY.refresh()
        print("টুল: %d টি" % len(tools.REGISTRY))
    elif word == "/time":
        try:
            from . import reminders
            reminders.main([])
        except ImportError:
            print(time.strftime("%Y-%m-%d %H:%M"))
    elif word == "/lang" and rest in ("bn", "en"):
        cfg["language"] = rest
        config.save(cfg)
        agent.set_language(rest)
        print("Language:", rest)
    elif word == "/addkey":
        from . import cli
        print(cli.addkey_from_text(text))
    else:
        return False
    return True


def cmd_chat():
    from . import cli, tools
    cfg = config.load()
    if not cli._ready(cfg):
        return 1
    try:
        import readline  # noqa: F401  arrow keys and history
    except ImportError:
        pass
    agent = cli._new_agent(cfg)
    spin = Spinner()
    wire(agent, spin)
    tools.REGISTRY.refresh()
    print()
    box(["P A D M A", "Version 3.8  -  AlaminXLabs", "",
         "Tools : %d" % len(tools.REGISTRY), "Model : %s" % model_name(agent)[:40],
         "Local : %s" % str(localllm.state().get("title") or "not installed")[:40],
         "Date  : %s" % time.strftime("%Y-%m-%d %H:%M")])
    print(paint("90", "/help লিখলে সব কমান্ড। কাজ থামাতে Ctrl+C।"))
    while True:
        try:
            mark = "\001\033[1;36m\002you ›\001\033[0m\002 " if COLOR else "you> "
            text = input("\n" + mark).strip()
        except (EOFError, KeyboardInterrupt):
            print("\nআবার দেখা হবে।")
            return 0
        if not text:
            continue
        if text in ("/exit", "/quit"):
            return 0
        if command(text, agent, cfg):
            continue
        spin.began = time.time()
        spin.start()
        try:
            reply = agent.say(text)
        except orr.ProviderError as e:
            spin.stop()
            print(paint("31", "Error: ") + str(e))
            continue
        except KeyboardInterrupt:
            spin.stop()
            print("থামালাম।")
            continue
        finally:
            spin.stop()
        show(reply)
        print(paint("90", "  %.0f সেকেন্ড" % (time.time() - spin.began)))


# TOOL_LIST
from . import toollist as _toollist
_toollist.attach_chat(globals())
