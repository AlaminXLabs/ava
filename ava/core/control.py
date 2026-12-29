"""Phase 1: a task record for every job, message commands, stop, resume, one session per chat."""
import contextlib
import fcntl
import json
import os
import re
import time

from ..cronlib import HOME

FILE = HOME / "tasks.json"
ROLE = re.compile(r"(?s)^\(Your role in this chat: .*?\)\n")
STOP = re.compile(r"(?i)^/?(stop( (the |this )?task)?|cancel( (the |this )?task)?|থামো|থাম|থামাও|বন্ধ করো|কাজ (বন্ধ করো|থামাও)|"
                  r"এই (task|টাস্ক|কাজ) (বন্ধ করো|থামাও))[\s।!.]*$")
LIST = re.compile(r"(?i)^(/tasks|(show |list )?(my |all )?tasks|task list|(সব |আমার |আজকের )?(টাস্ক|task|কাজের)( গুলো)? ?(দেখাও|তালিকা|রিপোর্ট)( দাও)?)[\s।?]*$")
SHOW = re.compile(r"(?i)^/?(?:show )?(?:task|টাস্ক) ?#?(\d+)( দেখাও)?[\s।]*$")
RESUME = re.compile(r"(?i)^(?:(?:/resume|/retry)(?: #?(\d+))?|(?:(?:task|টাস্ক) ?#?(\d+) )?"
                    r"(?:আবার )?(?:চালিয়ে যাও|চালু করো|চেষ্টা করো)|"
                    r"(?:continue|resume|retry)(?: task)?(?: #?(\d+))?)[\s।.]*$")
STATUS = re.compile(r"(?i)^(/status|(show )?status|স্ট্যাটাস( দেখাও| দাও)?)[\s।]*$")
LOGS = re.compile(r"(?i)^(/logs|(show )?logs|লগ (দেখাও|দাও))[\s।]*$")
HELP = re.compile(r"(?i)^(/control|control commands|help control|কন্ট্রোল কমান্ড( দেখাও)?)[\s।]*$")
MARKS = {"running": "চলছে", "done": "শেষ", "failed": "ব্যর্থ", "stopped": "থামানো",
         "interrupted": "অসমাপ্ত"}
HELP_TEXT = ("মেসেজ দিয়ে নিয়ন্ত্রণ:\nটাস্ক দেখাও (/tasks)\nটাস্ক 3 (বিস্তারিত)\n"
             "টাস্ক 3 চালিয়ে যাও (/resume 3)\nথামো (চলতি কাজ)\nস্ট্যাটাস (/status)\nলগ দেখাও (/logs)\n"
             "বাকি সব সাধারণ ভাষায় বলুন।")


EN_MARKS = {"running": "running", "done": "done", "failed": "failed", "stopped": "stopped",
            "interrupted": "unfinished"}
EN_HELP = ("Control by message:\nshow tasks\ntask 3 (details)\ncontinue task 3\nstop (current task)\n"
           "status\nlogs\nEverything else: just say it in your own words.")


def say_in(text, bn, en):
    """Reply in the language of the message (slash commands stay Bangla)."""
    return en if re.match(r"[A-Za-z]", text) else bn


class StopTask(KeyboardInterrupt):
    pass


@contextlib.contextmanager
def tasks(save=False):
    HOME.mkdir(parents=True, exist_ok=True)
    with open(str(HOME / "tasks.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            data = json.loads(FILE.read_text())
        except (OSError, ValueError):
            data = []
        for t in data:
            if t["status"] == "running" and not _alive(t.get("pid")):
                t["status"] = "interrupted"
        yield data
        if save:
            tmp = HOME / "tasks.tmp"
            tmp.write_text(json.dumps(data[-200:], ensure_ascii=False))
            os.chmod(str(tmp), 0o600)
            tmp.replace(FILE)


def _alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, TypeError, ValueError):
        return False


def _mine(agent, data):
    """A group only sees its own tasks; your private chat sees everything."""
    if getattr(agent, "memory_who", "owner") == "owner":
        return data
    return [t for t in data if t["session"] == getattr(agent, "session", "")]


def _update(number, **change):
    with tasks(save=True) as data:
        for t in data:
            if t["id"] == number:
                t.update(change)


def _start(agent):
    with tasks(save=True) as data:
        number = max([t["id"] for t in data] or [0]) + 1
        data.append({"id": number, "session": getattr(agent, "session", agent.source),
                     "source": agent.source, "text": agent._turn_task[:1500], "status": "running",
                     "pid": os.getpid(), "started": time.strftime("%m-%d %H:%M"),
                     "steps": [], "result": ""})
    return number


def _status():
    from .. import config, grants
    cfg = config.load()
    with tasks() as data:
        running = [t for t in data if t["status"] == "running"]
    lines = ["মডেল: %s" % cfg.get("openrouter", {}).get("model", "?"),
             "চলতি কাজ: %d" % len(running)]
    lines += ["অনুমতি %s: %s" % (name, grants.get(name))
              for name in sorted(cfg.get("grants") or {})]
    logs = HOME / "logs"
    if logs.is_dir():
        lines.append("লগ ফাইল: " + ", ".join(sorted(p.stem for p in logs.glob("*.log"))))
    return "\n".join(lines)


def _logs():
    out = []
    for path in sorted((HOME / "logs").glob("*.log")):
        with open(str(path), "rb") as f:
            f.seek(max(0, path.stat().st_size - 600))
            tail = f.read().decode("utf-8", "replace")
        tail = re.sub(r"(gh[pousr]_|github_pat_|sk-or-|gsk_|AVA-)[\w-]+|\d{8,}:[\w-]{30,}", "[গোপন]", tail)
        out.append("== %s\n%s" % (path.stem, tail.strip()))
    return "\n".join(out)[-3000:] or "(কোনো লগ নেই)"


def command(agent, text):
    """-> (reply or None, task to resume or None)"""
    if HELP.match(text):
        return say_in(text, HELP_TEXT, EN_HELP), None
    if STOP.match(text):
        return say_in(text, "এখন কোনো কাজ চলছে না।", "No task is running."), None
    if STATUS.match(text) or LOGS.match(text):
        if getattr(agent, "memory_who", "owner") != "owner":
            return say_in(text, "এটা শুধু ব্যক্তিগত চ্যাটে দেখানো হয়।",
                          "This is only shown in your private chat."), None
        if LOGS.match(text):
            return _logs(), None
        out = _status()
        for bn, en in (("মডেল", "Model"), ("চলতি কাজ", "Running tasks"), ("অনুমতি", "Permission"), ("লগ ফাইল", "Log files")):
            out = out.replace(bn, say_in(text, bn, en))
        return out, None
    found, again = SHOW.match(text), RESUME.match(text)
    if not (LIST.match(text) or found or again):
        return None, None
    with tasks() as data:
        rows = _mine(agent, data)
    marks = say_in(text, MARKS, EN_MARKS)
    if LIST.match(text):
        lines = ["#%d %s [%s] %s" % (t["id"], marks[t["status"]], t["started"],
                                     t["text"].replace("\n", " ")[:60]) for t in rows[-15:]]
        return "\n".join(lines) or say_in(text, "এখনো কোনো কাজের রেকর্ড নেই।", "No tasks yet."), None
    wanted = found.group(1) if found else again.group(1) or again.group(2) or again.group(3)
    if again and not wanted:
        rows = [t for t in rows if t["status"] in ("stopped", "interrupted", "failed")][-1:]
        if not rows:
            return None, None  # nothing unfinished: an ordinary message
    else:
        rows = [t for t in rows if t["id"] == int(wanted)]
    if not rows:
        return say_in(text, "এই নম্বরের কোনো কাজ নেই।", "There is no task with this number."), None
    task = rows[0]
    if again:
        if task["status"] == "running":
            return say_in(text, "কাজটা এখনো চলছে।", "This task is still running."), None
        return None, task
    return say_in(text, "#%d %s\n%s\n\nধাপ:\n%s\n\nফল: %s", "#%d %s\n%s\n\nSteps:\n%s\n\nResult: %s") % (
        task["id"], marks[task["status"]], task["text"],
        "\n".join(task["steps"][-12:]) or "-", task["result"][:800] or "-"), None


def install(Agent):
    plain_say, plain_call = Agent.say, Agent._call_tool

    def say(self, text):
        clean = ROLE.sub("", str(text)).strip()
        reply, task = command(self, clean)
        if reply is not None:
            return reply
        self._task, self._stopped, self._failed = None, False, False
        if task:
            self._task = task["id"]
            _update(task["id"], status="running", pid=os.getpid())
            text = ("%s\n\n(Continue this unfinished task. Steps already run:\n%s\nCheck what "
                    "was done before repeating anything that changes something.)"
                    % (task["text"], "\n".join(task["steps"][-12:]) or "none"))
        try:
            result = plain_say(self, text)
        except BaseException:
            if self._task:
                _update(self._task, status="failed")
            raise
        if self._task:
            state = "stopped" if self._stopped else "failed" if self._failed else "done"
            _update(self._task, status=state, result=str(result)[:1500])
            self._task = None
        if self._stopped:
            result = say_in(clean, "কাজ থামালাম। ", "Task stopped. ") + result.replace("(stopped)", "").strip()
        return result

    def call_tool(self, name, args):
        if not getattr(self, "_task", None):
            self._task = _start(self)
        out = plain_call(self, name, args)
        self._failed = str(out).startswith(("ERROR", "DENIED"))
        with tasks(save=True) as data:
            for t in data:
                if t["id"] == self._task:
                    t["steps"] = (t["steps"] + ["%s: %s" % (name, "ব্যর্থ" if self._failed else "হয়েছে")
                                                + " " + json.dumps(args, ensure_ascii=False, default=str)[:100]])[-40:]
        return out

    Agent.say, Agent._call_tool = say, call_tool


def install_gateway(Gateway):
    plain_handle, plain_agent, plain_event = Gateway.handle, Gateway._agent, Gateway._event

    def handle(self, m):
        self._now = m
        return plain_handle(self, m)

    def agent_for(self, uid):
        m = getattr(self, "_now", None)
        chat = m.chat if m else uid
        # in the chat apps every bot and group is its own session; elsewhere a private chat is one
        split = m and chat != uid and (not m.private or self.ch.name in ("githubchat", "appchat"))
        key = "%s@%s" % (uid, chat) if split else uid
        agent = plain_agent(self, key)
        agent.session = "%s:%s" % (self.ch.name, key)
        if m and not m.private:
            agent.memory_who = "chat-%s-%s" % (self.ch.name, chat)
        return agent

    def event(self, m, msg):
        plain_event(self, m, msg)
        try:
            found = self.ch.poll(0)
        except (OSError, ValueError, KeyError, EOFError):
            return
        stop = False
        for other in found:
            if other.chat == m.chat and other.uid == m.uid and STOP.match(ROLE.sub("", other.text).strip()):
                stop = True
            else:
                self.backlog_add(other)
        if stop:
            agent = self._agent(m.uid)
            agent._stopped = True
            raise StopTask()

    def backlog_add(self, message):
        self.ch.backlog.append(message)

    from .channel import Channel
    plain_wait = Channel.wait_reply

    def wait_reply(self, chat, uid, timeout):
        """An answer that arrived while a task was running is not lost."""
        for i, waiting in enumerate(self.backlog):
            if waiting.chat == chat and waiting.uid == uid:
                return self.backlog.pop(i).text
        return plain_wait(self, chat, uid, timeout)

    Channel.wait_reply = wait_reply

    Gateway.handle, Gateway._agent, Gateway._event = handle, agent_for, event
    Gateway.backlog_add = backlog_add
