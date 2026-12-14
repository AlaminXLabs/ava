import os
import re
import shlex

SAFE_CMDS = {
    "ls", "pwd", "cat", "head", "tail", "wc", "grep", "date", "whoami",
    "uname", "df", "du", "echo", "which", "id", "uptime", "stat", "file",
    "tree", "free",
}
GIT_SAFE = {"status", "log", "diff", "branch", "show"}
META = re.compile(r"[;&|<>`$\n\\]")

HARD_DENY = [
    r":\(\)\s*\{",
    r"\bmkfs",
    r"\bdd\b.*\bof=/dev/",
    r"\brm\s+(-\S+\s+)*(/|/\*|~|~/|\$home|\"\$home\")(\s|$)",
    r">\s*/dev/(sd|mmc|block)",
]
DANGER = [
    r"\brm\b",
    r"\bchmod\b",
    r"\bchown\b",
    r"\bkill\b",
    r"\bpkill\b",
    r"\bkillall\b",
    r"\breboot\b",
    r"\bshutdown\b",
    r"\bsudo\b|\bsu\b|\btsu\b",
    r"(curl|wget)[^|]*\|\s*(sh|bash|python)",
    r"\bpkg\s+(uninstall|remove)",
    r"\bpip3?\s+uninstall",
]


SRC = os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).lower()
SRC_REFS = re.compile(
    r"(?:" + re.escape(SRC) + r"|~/ava/ava|\$home/ava/ava|/ava/ava\b|(?:^|[\s/\"'=])ava/(?:core|tools|providers|memory)/"
    r"|(?:^|[\s/\"'=])ava/[a-z_]+\.py|~/ava(?:\s|/|$)|\$home/ava(?:\s|/|$))")
WRITES = re.compile(
    r"(?:>|\bsed\s+-\S*i|\btee\b|\bmv\b|\bcp\b|\brm\b|\brmdir\b|\btruncate\b|\bchmod\b|\bpatch\b|"
    r"\bgit\b[^;&|]*\b(?:checkout|reset|clean|restore|pull|apply|am|merge|rebase|stash|commit|push)\b|\bperl\b|"
    r"\binstall\b|\bdd\b|\bpython3?\s+-c\b|\b(?:sh|bash|zsh)\s+-c\b|\bnode\b|\bed\b|\bpip3?\s+install\b)")


def touches_source_for_writing(low):
    return bool(SRC_REFS.search(low) and WRITES.search(low))


def classify_shell(cmd):
    """Returns (level, reason). level: safe | ask | danger | deny"""
    low = cmd.lower()
    for p in HARD_DENY:
        if re.search(p, low):
            return "deny", "blocked: destructive command pattern"
    if touches_source_for_writing(low):
        return "deny", "AVA's own source code is protected (use ava-update to update AVA)"
    for p in DANGER:
        if re.search(p, low):
            return "danger", "potentially destructive command"
    if ".ava" in low:
        return "ask", "touches AVA config (contains API keys)"
    if META.search(cmd):
        return "ask", "uses shell operators (pipe, redirect, chaining)"
    try:
        parts = shlex.split(cmd)
    except ValueError:
        return "ask", "could not parse command"
    if not parts:
        return "deny", "empty command"
    base = parts[0]
    if base == "find":
        if any(t in parts for t in ("-delete", "-exec", "-ok", "-fdelete")):
            return "ask", "find with an action"
        return "safe", "read-only command"
    if base == "git":
        if len(parts) > 1 and parts[1] in GIT_SAFE:
            return "safe", "read-only git command"
        return "ask", "git command needs approval"
    if base in ("python", "python3") and parts[1:] in (["--version"], ["-V"]):
        return "safe", "version check"
    if base in SAFE_CMDS:
        return "safe", "read-only command"
    return "ask", "command needs approval"
