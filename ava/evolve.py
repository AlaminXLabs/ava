"""Self-improvement: learn from tasks that failed first and then worked."""
import json
import re
import time

from .cronlib import HOME
from .tools import selftest, skills

LOG = HOME / "lessons.jsonl"
# turns that read outside content are not learned from (prompt injection risk)
UNTRUSTED = {"web", "github", "telegram", "discord"}

ASK = (
    "You just finished a task in which some steps failed. Write one short reusable skill "
    "so next time it works on the first try. Use only what the log proves. No keys, "
    "passwords or personal data. Reply with exactly:\n"
    "NAME: short-slug\n<one line title>\n<numbered steps, exact commands, pitfalls>\n"
    "If an existing skill fits, reuse its name and include its still-correct steps. "
    "If there is nothing worth saving, reply only: SKIP"
)


def failed(result):
    if result.startswith(("ERROR", "DENIED")):
        return True
    return result.startswith("exit=") and not result.startswith("exit=0")


def worth_learning(log, answer):
    if not log or answer.startswith(("(stopped", "[WARNING", "[\u09b8\u09a4\u09b0")):
        return False
    if any(name in UNTRUSTED for name, _, _ in log):
        return False
    return any(failed(r) for _, _, r in log[:-1]) and not failed(log[-1][2])


def _record(entry):
    HOME.mkdir(parents=True, exist_ok=True)
    old = LOG.read_text().splitlines()[-199:] if LOG.is_file() else []
    old.append(json.dumps(entry, ensure_ascii=False))
    LOG.write_text("\n".join(old) + "\n")


def save_skill(text):
    """Save a model-written skill. Returns the skill name, or None if rejected."""
    m = re.match(r"\s*NAME:\s*([A-Za-z0-9_-]+)\s*\n(.+)", text, re.S)
    if not m:
        return None
    name = m.group(1).lower()
    if not name.startswith("auto-"):
        name = "auto-" + name  # never overwrite hand-made skills
    name = name[:40]
    path = skills.DIR / (name + ".md")
    old = path.read_text() if path.is_file() else None
    out = skills.run({"action": "save", "name": name, "content": m.group(2)})
    if out.startswith("ERROR"):
        return None
    if any(b.startswith("skill %s:" % name) for b in selftest._check_skills()[1]):
        if old is None:
            path.unlink()
        else:
            path.write_text(old)
        return None
    if old is not None:
        (skills.DIR / (name + ".bak")).write_text(old)
    return name


def after_task(agent, answer):
    """Called by the agent after every task. Never breaks the answer."""
    try:
        log = agent._turn_log
        if not worth_learning(log, answer):
            return answer
        steps = "\n".join("%s %s => %s" % (n, a, r[:300]) for n, a, r in log[-15:])
        have = ", ".join(skills.names()) or "none"
        reply = agent._chat([
            {"role": "system", "content": ASK},
            {"role": "user", "content": "Task: %s\nExisting skills: %s\nLog:\n%s"
                % (agent._turn_task[:500], have, steps)},
        ])
        name = save_skill(reply)
        _record({"time": time.strftime("%Y-%m-%d %H:%M"),
                 "task": agent._turn_task[:200], "skill": name})
        if name:
            agent.set_language(agent.language)  # reload prompt with the new skill
            agent._emit("learned: saved skill " + name)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        agent._emit("could not learn from this task: %s" % str(e)[:100])
    return answer
