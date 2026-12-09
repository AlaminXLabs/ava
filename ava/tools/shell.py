import subprocess

from ..core import permissions

NAME = "shell"
DESCRIPTION = 'Run a shell command in Termux. args: {"command": "<string>"}'


def _cmd(args):
    return str(args.get("command", "")).strip()


def check(args):
    cmd = _cmd(args)
    if not cmd:
        return "deny", "empty command"
    return permissions.classify_shell(cmd)


def summarize(args):
    return _cmd(args)


def run(args, cwd=None):
    cmd = _cmd(args)
    try:
        p = subprocess.run(
            ["sh", "-c", cmd],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return "ERROR: timed out after 60s"
    out = ((p.stdout or "") + (p.stderr or "")).strip()
    if len(out) > 4000:
        out = out[:2000] + "\n...[truncated]...\n" + out[-2000:]
    return "exit=%d\n%s" % (p.returncode, out)
