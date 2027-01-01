"""Run a short Python program."""
import subprocess
import sys

NAME = "execute_code"
TOOLSET = "terminal"
DESCRIPTION = ('Run Python code and get what it prints. args: {"code": "print(2**10)", "seconds": 60}. '
               "Better than many shell calls for loops, data and calculations.")


def check(args):
    from ..core import codescan
    code = str(args.get("code", ""))
    if not code.strip():
        return "deny", "empty code"
    if codescan.scan(code)[0] == "block":
        return "deny", "blocked by the safety scan (or a syntax error)"
    return "ask", "runs a program on the phone"


def summarize(args):
    return str(args.get("code", ""))[:300]


def run(args, cwd=None):
    if check(args)[0] == "deny":
        return "DENIED: blocked"
    try:
        seconds = max(1, min(int(args.get("seconds") or 60), 300))
        done = subprocess.run([sys.executable, "-c", str(args["code"])], cwd=cwd, timeout=seconds,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except subprocess.TimeoutExpired:
        return "ERROR: timed out"
    except (OSError, ValueError, KeyError) as e:
        return "ERROR: %s" % e
    out = done.stdout.decode("utf-8", "replace").strip() or "(printed nothing)"
    if len(out) > 4000:
        out = out[:2000] + "\n...\n" + out[-2000:]
    return out if done.returncode == 0 else "ERROR: exit %d\n%s" % (done.returncode, out)
