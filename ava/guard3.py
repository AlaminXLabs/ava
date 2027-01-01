"""AVA's own code: only Claude or OpenAI models may change it, after three approvals."""
import re
import threading
from pathlib import Path

from . import aiedits, localllm, tools
from .core import selfguard
from .providers import pool

ALLOWED = re.compile(r"(^|/)(claude|chatgpt|codex|gpt-(?!oss)|o[134](-|$))", re.I)
ASK_THREE = threading.local()


def note_models():
    plain_call, plain_local = pool._call, localllm.chat

    def call(p, messages):
        reply = plain_call(p, messages)
        ASK_THREE.model = "" if p.get("name") == "local" else str(p.get("model"))
        return reply

    def local(messages):
        ASK_THREE.model = ""
        return plain_local(messages)

    pool._call, localllm.chat = call, local


def snapshot():
    out = {}
    for path in Path(selfguard.PKG).rglob("*.py"):
        try:
            out[path] = path.read_bytes()
        except OSError:
            pass
    return out


def restore(before):
    changed = 0
    after = snapshot()
    for path, data in before.items():
        if after.get(path) != data:
            path.write_bytes(data)
            changed += 1
    for path in set(after) - set(before):
        path.unlink()
        changed += 1
    return changed


def source_targets(agent, name, args):
    files = tools.REGISTRY.get("files")
    if name == "files":
        return selfguard._targets(files, args, agent.cwd)
    if name == "apply_patch":
        return [e for e in args.get("edits") or [] if isinstance(e, dict)
                and selfguard.inside(files._path(str(e.get("path", "")) or ".", agent.cwd))]
    return []


def attach(agent_class):
    note_models()
    before_call = agent_class._call_tool

    def call(self, name, args):
        if name == "batch":
            for c in args.get("calls") or []:
                if isinstance(c, dict) and source_targets(self, c.get("name"), c.get("args") or {}):
                    return "DENIED: change AVA's code one step at a time, not in a batch"
        targets = source_targets(self, name, args)
        if targets and name == "apply_patch":
            return "DENIED: use the files tool (patch) for AVA's own code"
        if targets:
            model = getattr(ASK_THREE, "model", None)
            if not ALLOWED.search(self.model if model is None else model):
                return ("DENIED: only a Claude or OpenAI (GPT, Codex) model may change AVA's code. "
                        "Make a user tool with maketool instead.")
            summary = tools.REGISTRY.get("files").summarize(args)
            for number in (1, 2):  # the normal approval that follows is the third
                if not self.approver or not self.approver(
                        name, summary.replace("AVA SOURCE", "AVA SOURCE (%d/3)" % number, 1),
                        "danger", "changes AVA's own code"):
                    return "DENIED by user"
            result = before_call(self, name, args)
            if not result.startswith(("ERROR", "DENIED")):
                for path in targets:
                    aiedits.note(path)
            return result
        if name == "execute_code" and selfguard.MENTION.search(str(args.get("code", ""))):
            return "DENIED: " + selfguard.WHY
        if name == "process" and args.get("action") == "start" and selfguard._shell_blocked(
                str(args.get("command", "")), self.cwd):
            return "DENIED: " + selfguard.WHY
        if name == "files":
            return before_call(self, name, args)
        before = snapshot()
        result = before_call(self, name, args)
        if restore(before):
            return "DENIED: that changed AVA's code, so the change was undone. " + selfguard.WHY
        return result

    agent_class._call_tool = call
