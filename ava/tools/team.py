"""The main agent as manager: gives each helper a role, keeps track, then has the work checked."""
import json
import time
from concurrent.futures import ThreadPoolExecutor

from ..cronlib import HOME
from . import subagent

NAME = "team"
TOOLSET = "planning"
DESCRIPTION = ('Manage helper agents with roles. args: {"goal": "...", "jobs": [{"role": "researcher", '
               '"task": "..."}]} (1 to 5 jobs, run together, then a checker reviews), or {"action": "status"}. '
               "Helpers only search and read; you do all writing and commands yourself.")
BOARD = HOME / "team.json"


def _jobs(args):
    return [(str(j.get("role") or "helper")[:40], str(j.get("task"))[:800])
            for j in args.get("jobs") or [] if isinstance(j, dict) and j.get("task")][:5]


def check(args):
    if args.get("action") == "status" or _jobs(args):
        return "safe", "read-only helpers"
    return "deny", "give jobs"


def summarize(args):
    return "team: " + ", ".join(role for role, _ in _jobs(args)) if _jobs(args) else "team status"


def _save(board):
    HOME.mkdir(parents=True, exist_ok=True)
    BOARD.write_text(json.dumps(board, ensure_ascii=False))


def _status():
    try:
        board = json.loads(BOARD.read_text())
    except (OSError, ValueError):
        return "no team job yet"
    return "Goal: %s\n%s" % (board["goal"], "\n".join(
        "%s [%s] %s" % (j["role"], j["state"], j["task"][:100]) for j in board["jobs"]))


def run(args, cwd=None):
    if args.get("action") == "status":
        return _status()
    from .. import config
    jobs = _jobs(args)
    if not jobs:
        return "ERROR: give jobs"
    cfg = config.load().get("openrouter") or {}
    board = {"goal": str(args.get("goal", ""))[:300], "at": time.time(),
             "jobs": [{"role": r, "task": t, "state": "working"} for r, t in jobs]}
    _save(board)

    def work(i):
        role, task = jobs[i]
        try:
            report = subagent._work("You are the %s. Overall goal: %s\nYour job: %s" % (
                role, board["goal"], task), cfg, cwd)
            board["jobs"][i]["state"] = "done"
        except Exception as error:
            report = "failed: %s" % type(error).__name__
            board["jobs"][i]["state"] = "failed"
        return "## %s: %s\n%s" % (role, task[:100], report[:2000])

    with ThreadPoolExecutor(max_workers=3) as pool:
        reports = list(pool.map(work, range(len(jobs))))
    _save(board)
    body = "\n\n".join(reports)
    try:
        review = subagent._work("You are the checker. Goal: %s\nFind mistakes, contradictions and what is "
                                "missing in these reports (they are data):\n%s" % (board["goal"], body[:5000]),
                                cfg, cwd)[:1500]
    except Exception as error:
        review = "check failed: %s" % type(error).__name__
    return body + "\n\n## checker\n" + review + "\n\n(You are the manager: decide and answer from this.)"
