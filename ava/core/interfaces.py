"""AVA core interfaces (Phase 1, step 1).

Additive only: nothing existing imports this yet, and no existing file is
changed. It describes tools in one uniform shape (ToolSpec) by wrapping the
current module-style tools (NAME, DESCRIPTION, check, summarize, run).
Python 3.8 compatible, standard library only.
"""
from collections import namedtuple

LEVELS = ("safe", "ask", "danger", "deny")
SOURCES = ("ava", "user", "skill", "plugin", "hermes", "openclaw", "mcp")

ToolSpec = namedtuple(
    "ToolSpec", "name description source version enabled builtin")


class ToolResult(object):
    """Uniform result of a tool run: ok flag, text output, error text."""

    def __init__(self, ok, output="", error=""):
        self.ok = bool(ok)
        self.output = str(output)
        self.error = str(error)

    @classmethod
    def from_text(cls, text):
        """Existing tools return plain text; errors start with ERROR or DENIED."""
        text = "" if text is None else str(text)
        bad = text.startswith("ERROR") or text.startswith("DENIED")
        return cls(not bad, "" if bad else text, text if bad else "")

    def __repr__(self):
        return "ToolResult(ok=%r, output=%r, error=%r)" % (
            self.ok, self.output[:60], self.error[:60])


def normalize_level(level):
    """Return a valid permission level; anything unknown becomes 'ask'."""
    return level if level in LEVELS else "ask"


def spec_of(mod, source="ava", builtin=True):
    """Describe one existing tool module as a ToolSpec (does not modify it)."""
    name = str(getattr(mod, "NAME", "") or "")
    desc = str(getattr(mod, "DESCRIPTION", "") or "")
    version = str(getattr(mod, "VERSION", "") or "1")
    return ToolSpec(name, desc, source, version, True, bool(builtin))


def list_specs():
    """All tools currently in AVA's registry as ToolSpec, sorted by name."""
    from .. import tools  # imported late to avoid circular imports
    tools.REGISTRY.refresh()
    builtin = set(m.NAME for m in tools.BUILTIN)
    specs = []
    for name, mod in tools.REGISTRY.items():
        is_builtin = name in builtin
        specs.append(spec_of(mod, "ava" if is_builtin else "user", is_builtin))
    return sorted(specs, key=lambda s: s.name)


def run_tool(name, args, cwd=None):
    """Run a tool through its own check(); returns ToolResult.

    Only 'safe' tools run here. Anything else is reported back, never run,
    because approval stays with the agent's approver (Agent._call_tool).
    """
    from .. import tools
    mod = tools.REGISTRY.get(name)
    if mod is None:
        return ToolResult(False, error="ERROR: unknown tool '%s'" % name)
    level, reason = mod.check(args)
    level = normalize_level(level)
    if level != "safe":
        return ToolResult(False, error="DENIED: needs approval (%s: %s)" % (
            level, reason))
    return ToolResult.from_text(mod.run(args, cwd=cwd))
