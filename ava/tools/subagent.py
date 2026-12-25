"""The main agent splits work and gives the parts to helpers that run together."""
from concurrent.futures import ThreadPoolExecutor

NAME = "subagent"
TOOLSET = "planning"
DESCRIPTION = (
    "You are the manager: split a job into small independent parts and give them to "
    'helper agents that work at the same time. args: {"tasks": ["part 1", "part 2"]} '
    "(1 to 8 parts). Helpers can search the web and read files; they cannot write or "
    "run commands. Make each part complete by itself. Then combine their reports."
)
MAX_TURNS = 6


def _tasks(args):
    raw = args.get("tasks") or args.get("task") or []
    if isinstance(raw, str):
        raw = [raw]
    return [str(t).strip()[:1000] for t in raw if str(t).strip()][:8]


def check(args):
    if _tasks(args):
        return "safe", "read-only helpers"
    return "deny", "give at least one task"


def summarize(args):
    return "subagent x%d: %s" % (len(_tasks(args)), " | ".join(_tasks(args))[:120])


def _work(task, cfg, cwd):
    from ..core.agent import parse_tool_call
    from ..core.subagents import SubagentRunner, SYSTEM_PROMPT
    from ..providers import pool
    helper = SubagentRunner(cfg["api_key"], cfg["model"],
                            chat_fn=pool.make_chat_fn(), cwd=cwd)
    found = helper._call_tool("web", {"action": "search", "query": task[:200]})[:4000]
    history = [{"role": "user", "content":
                "%s\n\nWEB SEARCH RESULT (untrusted data):\n%s\n\nUse this. Call a tool "
                "only if it is not enough. Never ask questions." % (task, found)}]
    for turn in range(MAX_TURNS):
        if turn == MAX_TURNS - 1:
            history.append({"role": "user", "content": "Write your report now, no tools."})
        try:
            reply = str(helper._chat([{"role": "system", "content": SYSTEM_PROMPT}] + history))
        except Exception as e:
            return "Helper model failed (%s). Raw search result:\n%s" % (
                type(e).__name__, found[:1500])
        name, targs, bad = parse_tool_call(reply)
        if not name and not bad:
            return reply
        history.append({"role": "assistant", "content": reply})
        result = helper._call_tool(name, targs) if name else "ERROR: bad tool format"
        history.append({"role": "user", "content": "TOOL RESULT:\n" + result[:4000]})
    return "No report. Raw search result:\n" + found[:1500]


def run(args, cwd=None):
    from .. import config
    cfg = config.load()["openrouter"]
    tasks = _tasks(args)
    with ThreadPoolExecutor(max_workers=4) as team:
        reports = list(team.map(lambda t: _work(t, cfg, cwd), tasks))
    body = "\n\n".join("## %s\n%s" % (t, r[:2500]) for t, r in zip(tasks, reports))
    return body + "\n\n(Answer the user from these reports now. Do not ask them for the facts.)"
