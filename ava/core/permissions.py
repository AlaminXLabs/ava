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


def classify_shell(cmd):
    """Returns (level, reason). level: safe | ask | danger | deny"""
    low = cmd.lower()
    for p in HARD_DENY:
        if re.search(p, low):
            return "deny", "blocked: destructive command pattern"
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
