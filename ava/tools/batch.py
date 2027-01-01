"""Several tool calls in one step (run by the agent, see fast2.py)."""
NAME = "batch"
TOOLSET = "toolbox"
DESCRIPTION = ('Run up to 6 tool calls in one step; read-only ones run at the same time. '
               'args: {"calls": [{"name": "web", "args": {...}}, {"name": "files", "args": {...}}]}')


def check(args):
    return "safe", "each call inside is checked on its own"


def summarize(args):
    return ", ".join(str(c.get("name")) for c in args.get("calls") or [] if isinstance(c, dict))


def run(args, cwd=None):
    return "ERROR: batch works only inside the agent"
