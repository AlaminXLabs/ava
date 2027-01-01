"""Full instructions of one tool, loaded only when needed."""
NAME = "tool_help"
TOOLSET = "toolbox"
DESCRIPTION = 'Show how to call a tool. args: {"name": "tool name"} (several: "a,b")'


def check(args):
    return "safe", "only reads tool descriptions"


def summarize(args):
    return str(args.get("name", ""))


def run(args, cwd=None):
    from . import REGISTRY
    out = []
    for name in str(args.get("name", "")).split(",")[:5]:
        mod = REGISTRY.get(name.strip())
        out.append("%s: %s" % (name.strip(), mod.DESCRIPTION if mod else "no such tool"))
    return "\n\n".join(out)
