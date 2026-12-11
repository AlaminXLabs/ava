"""Static safety scan for Python code AVA did not ship (Phase 2, step 1).

Used later for user tools, skill code and plugins. Additive: nothing calls
it yet, so no existing behaviour changes. It only READS source text, it
never runs it. Python 3.8 compatible, standard library only.

verdict: "ok" (nothing risky), "review" (ask the owner), "block" (refuse).
This is a safety net, not a sandbox: a clever author can still evade it,
so the owner's approval stays required for new code.
"""
import ast
from collections import namedtuple

Finding = namedtuple("Finding", "severity line rule detail")

BLOCK_CALLS = {
    "eval": "eval of dynamic code", "exec": "exec of dynamic code",
    "compile": "compile of dynamic code", "__import__": "dynamic import",
    "os.system": "runs a shell command", "os.popen": "runs a shell command",
    "os.execv": "replaces the process", "os.execvp": "replaces the process",
    "ctypes.CDLL": "loads native code", "pickle.loads": "unsafe unpickle",
    "pickle.load": "unsafe unpickle", "marshal.loads": "unsafe unmarshal",
}
REVIEW_CALLS = {
    "shutil.rmtree": "deletes a folder tree", "os.remove": "deletes a file",
    "os.unlink": "deletes a file", "os.rmdir": "deletes a folder",
    "os.chmod": "changes permissions", "os.kill": "kills a process",
    "socket.socket": "opens a network socket",
    "urllib.request.urlopen": "network request",
    "subprocess.run": "runs a program", "subprocess.Popen": "runs a program",
    "subprocess.call": "runs a program",
    "subprocess.check_output": "runs a program",
}
BLOCK_IMPORTS = {"ctypes", "marshal"}
SECRET_HINTS = (".ava/config", "config.json", ".ava/env", "/.ssh", "id_rsa",
                "api_key", "grants.log")


def _dotted(node):
    """'os.system' for an ast Attribute/Name chain, else ''."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def scan(source):
    """Return (verdict, [Finding, ...]) for Python source text."""
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return "block", [Finding("high", e.lineno or 0, "syntax", e.msg)]
    found = []
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Call):
            name = _dotted(node.func)
            if name in BLOCK_CALLS:
                found.append(Finding("high", line, name, BLOCK_CALLS[name]))
            elif name in REVIEW_CALLS:
                found.append(Finding("medium", line, name, REVIEW_CALLS[name]))
            for kw in node.keywords:
                if (kw.arg == "shell" and isinstance(kw.value, ast.Constant)
                        and kw.value.value is True):
                    found.append(Finding("high", line, "shell=True",
                                         "shell string execution"))
            if name == "getattr" and len(node.args) >= 2 and isinstance(
                    node.args[1], ast.Constant) and isinstance(
                    node.args[1].value, str) and node.args[1].value in (
                    "system", "popen", "exec", "eval"):
                found.append(Finding("high", line, "getattr",
                                     "hidden dangerous call"))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(
                node, ast.Import) else [node.module or ""]
            for n in names:
                if n.split(".")[0] in BLOCK_IMPORTS:
                    found.append(Finding("high", line, "import " + n,
                                         "risky module"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            low = node.value.lower()
            for hint in SECRET_HINTS:
                if hint in low:
                    found.append(Finding("high", line, "secret-path",
                                         "mentions " + hint))
                    break
    if any(f.severity == "high" for f in found):
        verdict = "block"
    elif found:
        verdict = "review"
    else:
        verdict = "ok"
    return verdict, sorted(found, key=lambda f: (f.line, f.rule))


def report(source):
    """Short human-readable text for the approval question."""
    verdict, found = scan(source)
    if not found:
        return "scan: ok (no risky calls found)"
    rows = ["  line %s [%s] %s: %s" % (f.line, f.severity, f.rule, f.detail)
            for f in found[:12]]
    return "scan: %s\n%s" % (verdict, "\n".join(rows))
