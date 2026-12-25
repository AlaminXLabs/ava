"""Self-improvement, Hermes-style: after a task AVA saves what it learned as a skill.
It learns after (a) a task that needed 5 or more tool calls, or (b) a task that hit errors
and then worked. Skills are saved in ~/.ava/skills/<name>/SKILL.md and listed in the next prompt."""
import json
import re
import time

from .cronlib import HOME
from .tools import skills

LOG = HOME / "lessons.jsonl"
MIN_STEPS = 5
# turns that read outside content are not learned from (prompt injection risk)
UNTRUSTED = {"web", "github", "telegram", "discord"}
HOUSEKEEPING = {"skills"}

ASK = (
    "You just finished a task. Write ONE short reusable skill so next time it works on the first try. "
    "Use only what the log proves. No keys, passwords or personal data. Reply with exactly:\n"
    "NAME: short-slug\nDESCRIPTION: what it is for, at most 60 characters\n"
    "## When to Use\n<one or two lines>\n## Procedure\n<numbered steps with exact commands>\n"
    "## Pitfalls\n<what failed and why>\n## Verification\n<how to check it worked>\n"
    "If an existing skill fits, reuse its name and include its still-correct steps. "
    "If there is nothing worth saving, reply only: SKIP"
)


def failed(result):
    if result.startswith(("ERROR", "DENIED")):
        return True
    return result.startswith("exit=") and not result.startswith("exit=0")


def _skill_written(log):
    return any(n == "skills" and not failed(r) and
               any('"action": "%s"' % w in a for w in ("create", "patch", "edit", "save", "write_file"))
               for n, a, r in log)


def worth_learning(log, answer):
    if not log or answer.startswith(("(stopped", "[WARNING", "[সতর")):
        return False
    if any(name in UNTRUSTED for name, _, _ in log):
        return False
    if failed(log[-1][2]) or _skill_written(log):
        return False  # unfinished, or the model already saved a skill itself
    real = [x for x in log if x[0] not in HOUSEKEEPING]
    had_errors = any(failed(r) for _, _, r in log[:-1])
    return had_errors or len(real) >= MIN_STEPS


def _record(entry):
    HOME.mkdir(parents=True, exist_ok=True)
    old = LOG.read_text().splitlines()[-199:] if LOG.is_file() else []
    old.append(json.dumps(entry, ensure_ascii=False))
    LOG.write_text("\n".join(old) + "\n")


def parse_skill(text):
    """Model reply -> (name, content), or None. Writes nothing."""
    m = re.match(r"\s*NAME:\s*([A-Za-z0-9_-]+)\s*\n(.+)", text, re.S)
    if not m:
        return None
    name = m.group(1).lower()
    if not name.startswith("auto-"):
        name = "auto-" + name  # never overwrite hand-made skills
    name = name[:40]
    rest = m.group(2).strip()
    d = re.match(r"DESCRIPTION:[ \t]*([^\n]+)\n?(.*)", rest, re.S)
    if d:
        desc, body = d.group(1).strip(), d.group(2).strip()
    else:
        lines = rest.splitlines()
        desc, body = lines[0].strip("# ").strip(), rest
    if not body:
        return None
    return name, skills.make_content(name, desc, body, "auto")


def save_skill(text):
    """Save a model-written skill directly. Returns the skill name, or None if rejected."""
    parsed = parse_skill(text)
    if not parsed:
        return None
    name, content = parsed
    had, prev = skills.path(name) is not None, skills.prev_version(name)
    ok, _ = skills.write(name, content, "auto", "upsert")
    if not ok:
        return None
    if skills.problems(name):
        skills.rollback(name, had, prev)
        return None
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
        from . import skill_learning
        if skill_learning.approval_required():
            name, msg = skill_learning.stage_reply(parse_skill(reply), agent._turn_task)
            _record({"time": time.strftime("%Y-%m-%d %H:%M"), "task": agent._turn_task[:200],
                     "skill": None, "proposed": name})
            if name:
                agent._emit("learned: proposed skill %s (waiting for your OK: ava-skills pending)" % name)
            elif msg:
                agent._emit("skill proposal not kept: " + msg[:100])
            return answer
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


# LEARN_SOONER: learn after 3 real steps; never learn from helper (web) results
MIN_STEPS = 3
UNTRUSTED.add("subagent")
