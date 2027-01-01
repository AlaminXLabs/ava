"""One shared brain for every messaging platform (Phase 8, step 1).

A platform only has to say how to RECEIVE and SEND text (a Channel). The
Gateway then gives it everything AVA already does on Telegram/Discord/
WhatsApp: owner-only control, the same Agent (shell, files, web, your own
tools and skills), the same long-term memory, approvals asked in the chat,
and the per-platform permission level from `ava grants`.

Additive: the existing Telegram/Discord/WhatsApp bots are not touched.
Python 3.8 compatible, standard library only.
"""
import json
import os
import time
from collections import namedtuple

Incoming = namedtuple("Incoming", "uid chat text name private")
Incoming.__new__.__defaults__ = ("", True)

HELP = ("AVA ready. Send any task in plain words; I will plan, run it and report.\n"
        "/clear forget this chat   /model   /lang bn|en   /tools   /skills   "
        "/myid   /help")


def chunks(text, size):
    """Split long text into pieces of at most `size` characters."""
    text = str(text)
    if size <= 0 or len(text) <= size:
        return [text]
    out = []
    while text:
        cut = text.rfind("\n", 0, size) if len(text) > size else len(text)
        if cut < size // 2:
            cut = min(size, len(text))
        out.append(text[:cut])
        text = text[cut:].lstrip("\n")
    return out


class Channel(object):
    """Base class for a messaging platform. Override poll() and send()."""

    name = "channel"
    max_len = 3500

    def __init__(self):
        self.backlog = []

    def poll(self, timeout):
        """Wait up to `timeout` seconds; return a list of Incoming (maybe [])."""
        raise NotImplementedError

    def send(self, chat, text):
        raise NotImplementedError

    def typing(self, chat):
        """Optional 'typing...' signal."""

    def next_messages(self, timeout):
        if self.backlog:
            out, self.backlog = self.backlog, []
            return out
        return self.poll(timeout)

    def wait_reply(self, chat, uid, timeout):
        """Text of the next message from `uid` in `chat`, or None on timeout.
        Messages from others are kept in the backlog, never lost."""
        end = time.time() + timeout
        while time.time() < end:
            for m in self.poll(max(0.1, min(5.0, end - time.time()))):
                if m.uid == uid and m.chat == chat:
                    return m.text
                self.backlog.append(m)
        return None


class Gateway(object):
    def __init__(self, channel, owners, agent_factory=None, public=False,
                 approve_timeout=180, history_file=None):
        from .. import config
        self.ch = channel
        self.owners = set(str(o) for o in owners)
        self.public = bool(public)
        self.approve_timeout = approve_timeout
        self.agent_factory = agent_factory or self._default_factory
        self.history_file = history_file or (
            config.HOME / "channels" / ("%s_history.json" % channel.name))
        self.agents = {}
        self.errors = 0
        self.handled = 0

    # ---------------------------------------------------------- history
    def _load_all(self):
        try:
            data = json.loads(self.history_file.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _history_for(self, uid):
        h = self._load_all().get(str(uid), [])
        return [m for m in h if isinstance(m, dict) and "role" in m and "content" in m]

    def _saver(self, uid):
        def save(history):
            data = self._load_all()
            data[str(uid)] = history[-200:]
            self.history_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.history_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False))
            os.chmod(str(tmp), 0o600)
            tmp.replace(self.history_file)
        return save

    # ----------------------------------------------------------- agent
    def _default_factory(self, history, on_change):
        from .. import config
        from ..providers import pool
        from .agent import Agent
        cfg = config.load()
        o = cfg.get("openrouter", {})
        return Agent(o.get("api_key", ""), o.get("model", ""), history=history,
                     language=cfg.get("language", "en"), on_change=on_change,
                     chat_fn=pool.make_chat_fn(), source=self.ch.name)

    def _agent(self, uid):
        a = self.agents.get(uid)
        if a is None:
            a = self.agent_factory(self._history_for(uid), self._saver(uid))
            self.agents[uid] = a
        return a

    # ------------------------------------------------------- messaging
    def _send(self, chat, text):
        for part in chunks(text, self.ch.max_len):
            try:
                self.ch.send(chat, part)
            except Exception as e:
                self.errors += 1
                print("%s: send failed: %s" % (self.ch.name, type(e).__name__))

    def _approver(self, m):
        from .. import grants
        state = {"always": False}

        def approver(tool, summary, level, reason):
            if state["always"] and level != "danger":
                return True
            tag = "DANGEROUS! " if level == "danger" else ""
            self._send(m.chat, "Approval needed. %s%s\n%s: %s\nReply: yes (this step) / "
                       "always (rest of this task, not for dangerous ones) / anything "
                       "else = no. Waits %d s." % (tag, reason, tool, summary[:600],
                                                   self.approve_timeout))
            ans = self.ch.wait_reply(m.chat, m.uid, self.approve_timeout)
            if ans is None:
                self._send(m.chat, "No reply, cancelled.")
                return False
            a = ans.strip().lower()
            if a == "always":
                state["always"] = True
            return a in ("yes", "y", "always")
        return grants.wrap(self.ch.name, approver)

    def _event(self, m, msg):
        if str(msg).startswith(("->", "!!")):
            self._send(m.chat, "[tool] " + str(msg)[:300])

    # -------------------------------------------------------- commands
    def _command(self, m, text):
        """Reply text for a slash command, or None if it is not one."""
        low = text.lower()
        if low in ("/start", "/help"):
            return HELP
        if low == "/myid":
            return "Your id on %s: %s" % (self.ch.name, m.uid)
        if not low.startswith("/"):
            return None
        agent = self._agent(m.uid)
        if low == "/clear":
            agent.clear()
            return "Memory of this chat cleared (saved facts and skills stay)."
        if low == "/model":
            return str(agent.model)
        if low.startswith("/lang"):
            parts = low.split()
            if len(parts) == 2 and parts[1] in ("bn", "en"):
                from .. import config
                cfg = config.load()
                cfg["language"] = parts[1]
                config.save(cfg)
                agent.set_language(parts[1])
                return "Language set to " + parts[1]
            return "Use: /lang bn  or  /lang en"
        if low == "/tools":
            from .. import tools
            tools.REGISTRY.refresh()
            return "Tools: " + ", ".join(sorted(tools.REGISTRY))
        if low == "/skills":
            from ..tools import skills
            rows = skills.index()
            return "\n".join("- %s: %s" % (n, d) for n, d, _ in rows[:40]) or "(no skills yet)"
        return None  # unknown slash words may be skill shortcuts: /skill-name task

    # ---------------------------------------------------------- public
    def _public(self, m):
        from ..providers import pool
        if m.text.strip().lower() in ("/start", "/help"):
            self._send(m.chat, "Hello! I am Padma. Send me a question.")
            return
        if m.text.strip().lower() == "/myid":
            self._send(m.chat, "Your id on %s: %s" % (self.ch.name, m.uid))
            return
        if len(m.text) > 2000 or m.text.startswith("/"):
            return
        key = "public:" + m.uid
        hist = self._history_for(key)[-20:]
        msgs = [{"role": "system", "content": "You are Padma, a helpful AI chat assistant. "
                 "Reply in the user's language. You have no tools or private data."}]
        msgs += hist + [{"role": "user", "content": m.text}]
        answer = str(pool.make_chat_fn()(msgs))
        hist += [{"role": "user", "content": m.text},
                 {"role": "assistant", "content": answer}]
        self._saver(key)(hist[-40:])
        self._send(m.chat, answer)

    # ------------------------------------------------------------ main
    def handle(self, m):
        from ..providers import openrouter as orr
        text = (m.text or "").strip()
        if not text:
            return
        self.handled += 1
        if m.uid not in self.owners:
            if text.lower() == "/myid":
                self._send(m.chat, "Your id on %s: %s" % (self.ch.name, m.uid))
            elif self.public:
                try:
                    self._public(m)
                except Exception as e:
                    self.errors += 1
                    self._send(m.chat, "Sorry, I could not answer that.")
            return
        reply = self._command(m, text)
        if reply is not None:
            self._send(m.chat, reply)
            return
        agent = self._agent(m.uid)
        agent.approver = self._approver(m)
        agent.on_event = lambda msg, mm=m: self._event(mm, msg)
        self.ch.typing(m.chat)
        try:
            reply = agent.say(text)
        except orr.ProviderError as e:
            reply = "Provider error: %s" % e
        except Exception as e:
            self.errors += 1
            reply = "Error: %s" % type(e).__name__
        self._send(m.chat, reply)

    def run(self, should_stop=lambda: False):
        wait = 2
        while not should_stop():
            try:
                msgs = self.ch.next_messages(20)
                wait = 2
            except EOFError:
                return
            except Exception as e:
                self.errors += 1
                print("%s: receive failed (%s); retry in %ds" % (
                    self.ch.name, type(e).__name__, wait))
                time.sleep(wait)
                wait = min(wait * 2, 60)
                continue
            for m in msgs:
                self.handle(m)

    def health(self):
        return {"channel": self.ch.name, "owners": len(self.owners),
                "handled": self.handled, "errors": self.errors}


# PHASE1
from . import control as _control
_control.install_gateway(Gateway)
