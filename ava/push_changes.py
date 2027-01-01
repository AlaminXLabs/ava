"""List the changed source files and push only those to GitHub."""
import base64
import os
import re
import subprocess
import sys
import tempfile

from . import config

TOP = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SECRET = re.compile(r"ghp_[A-Za-z0-9]{36}|github_pat_\w{60,}|sk-or-v1-[a-f0-9]{40,}|"
                    r"gsk_[A-Za-z0-9]{40,}|AIza[A-Za-z0-9_-]{35}|EAA[A-Za-z0-9]{100,}|"
                    r"\b\d{8,11}:AA[A-Za-z0-9_-]{33}")
ROOT_FILES = ("README.md", "CHANGELOG.md", "PROGRESS.md", "pyproject.toml", "install.sh")


def git(*args, **kwargs):
    return subprocess.run(["git", "-C", TOP] + list(args), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True,
                          timeout=kwargs.get("timeout", 60))


def wanted(path):
    """Only AVA's own source; never backups, caches or the user's other projects."""
    if ".bak" in path or "__pycache__" in path or path.endswith((".pyc", ".log", ".json")):
        return False
    return path.startswith(("ava/", "tests/")) or path in ROOT_FILES


def changed():
    """-> (files not yet committed, files committed but not pushed)."""
    out = git("status", "--porcelain", "--untracked-files=all", "--no-renames").stdout
    new = [(line[:2].strip(), line[3:].strip('"')) for line in out.splitlines()]
    new = [(state, path) for state, path in new if wanted(path)]
    waiting = git("diff", "--name-only", "@{u}..HEAD")
    return new, waiting.stdout.split() if waiting.returncode == 0 else []


def find_secret(files):
    for state, path in files:
        if state == "??":
            with open(os.path.join(TOP, path), encoding="utf-8", errors="ignore") as f:
                text = f.read()
        else:
            diff = git("diff", "HEAD", "--", path).stdout
            text = "\n".join(l for l in diff.splitlines() if l.startswith("+"))
        if SECRET.search(text):
            return path
    return None


def run_tests():
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, HOME=home, AVA_HOME=os.path.join(home, ".ava"),
                   PYTHONPATH=TOP)
        try:
            p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                               cwd=TOP, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, universal_newlines=True, timeout=240)
        except subprocess.TimeoutExpired:
            return "টেস্ট: সময় শেষ"
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    return "টেস্ট: " + ("✅ " if p.returncode == 0 else "❌ ") + " ".join(lines[-2:])[-200:]


def plan():
    if git("rev-parse", "--git-dir").returncode:
        return "❌ %s কোনো git রিপো নয়।" % TOP
    new, waiting = changed()
    if not new and not waiting:
        return "আপলোড করার মতো কোনো বদল নেই।"
    lines = ["আপলোড হবে (%d টা ফাইল):" % (len(new) + len(waiting))]
    for state, path in new:
        size = os.path.getsize(os.path.join(TOP, path)) if "D" not in state else 0
        mark = "নতুন" if state in ("??", "A") else "মোছা" if "D" in state else "বদল"
        lines.append("• %s %s (%.1f KB)" % (mark, path, size / 1024.0))
    lines += ["• আপলোড বাকি " + p for p in waiting]
    remote = git("remote", "get-url", "origin").stdout.strip()
    lines.append("\nকোথায়: %s" % re.sub(r"//[^/@]+@", "//", remote))
    lines.append(run_tests())
    lines.append("আপলোড করতে লিখুন: publish yes")
    return "\n".join(lines)


def push():
    new, waiting = changed()
    if not new and not waiting:
        return "আপলোড করার মতো কিছু নেই।"
    token = (config.load().get("github") or {}).get("token")
    remote = git("remote", "get-url", "origin").stdout.strip()
    if not token or not remote.startswith("https://github.com/"):
        return "❌ GitHub টোকেন বা https রিমোট নেই।"
    bad = find_secret(new)
    if bad:
        return "❌ %s ফাইলে গোপন কী-র মতো লেখা আছে, তাই আপলোড বন্ধ।" % bad
    if new:
        paths = [path for _, path in new]
        git("add", "-A", "--", *paths)
        who = [] if git("config", "user.email").stdout.strip() else [
            "-c", "user.name=AVA", "-c", "user.email=ava@users.noreply.github.com"]
        done = git(*(who + ["commit", "-m", "AVA update: %d files" % len(paths), "--"] + paths))
        if done.returncode:
            return "❌ commit হয়নি: " + done.stderr[-300:]
    auth = base64.b64encode(("x-access-token:" + token).encode()).decode()
    os.environ["GIT_CONFIG_COUNT"] = "1"
    os.environ["GIT_CONFIG_KEY_0"] = "http.extraHeader"
    os.environ["GIT_CONFIG_VALUE_0"] = "Authorization: Basic " + auth
    try:
        sent = git("pull", "--rebase", "--autostash", timeout=180)
        if sent.returncode:
            git("rebase", "--abort")
        else:
            sent = git("push", "origin", "HEAD", timeout=180)
    finally:
        for key in ("COUNT", "KEY_0", "VALUE_0"):
            os.environ.pop("GIT_CONFIG_" + key, None)
    if sent.returncode:
        return "❌ push হয়নি (ফাইল ফোনে commit হয়ে আছে):\n" + sent.stderr[-500:]
    return "✅ GitHub-এ আপলোড হয়েছে: %d টা ফাইল।" % (len(new) + len(waiting))


# AI_CODE_ASK
from . import aiedits as _aiedits

_all_changed, _plain_plan = changed, plan


def changed():
    new, waiting = _all_changed()
    mine = set(_aiedits.all_files())
    return [item for item in new if item[1] not in mine], waiting


def plan():
    mine = [path for _, path in _all_changed()[0] if path in set(_aiedits.all_files())]
    if mine and sys.stdin.isatty():
        print("AVA wrote changes in:\n  " + "\n  ".join(mine))
        if input("Upload these to GitHub too? (yes/no): ").strip().lower() == "yes":
            for path in mine:
                _aiedits.allow(path)
            mine = []
    text = _plain_plan()
    if mine:
        text += "\nNot uploaded (written by AVA): " + ", ".join(mine)
    return text


# API_UPLOAD: "ava publish" uploads through the GitHub API, no rebase
def plan():
    from . import source
    return source.plan()


def push():
    from . import source
    return source.upload()
