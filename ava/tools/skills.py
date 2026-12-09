import re

from ..cronlib import HOME

NAME = "skills"
DESCRIPTION = (
    'Reusable skills: how-to notes saved from earlier work. '
    'args: {"action": "list"|"read"|"save"|"delete", "name": "<slug>", "content": "<markdown>"}. '
    'Before a hard task, list and read any matching skill. After finishing a task that took '
    'several steps or needed fixing, save a skill (clear numbered steps, exact commands, '
    'pitfalls). Saving with an existing name improves that skill. Never put keys or passwords in a skill.'
)
DIR = HOME / "skills"
SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{1,40}$")
SECRET = re.compile(r"sk-or-v1-[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}")


def _s(args, key):
    return str(args.get(key, "")).strip()


def names():
    if not DIR.is_dir():
        return []
    return sorted(p.stem for p in DIR.glob("*.md"))


def check(args):
    action = _s(args, "action")
    if action in ("list", "read", "save"):
        return "safe", "skill notes (text files in AVA's own folder)"
    if action == "delete":
        return "ask", "deletes a saved skill"
    return "deny", "unknown skills action"


def summarize(args):
    return "%s %s" % (_s(args, "action"), _s(args, "name"))


def run(args, cwd=None):
    action = _s(args, "action")
    name = _s(args, "name").lower()
    if action == "list":
        rows = []
        for n in names():
            first = (DIR / (n + ".md")).read_text().strip().splitlines()[:1]
            rows.append("%s: %s" % (n, first[0][:80] if first else ""))
        return "\n".join(rows) or "(no skills saved yet)"
    if not SLUG.match(name):
        return "ERROR: name must be a short slug like fix-pip-error"
    path = DIR / (name + ".md")
    if action == "read":
        return path.read_text()[:6000] if path.is_file() else "ERROR: no such skill"
    if action == "save":
        content = str(args.get("content", "")).strip()
        if not content or len(content) > 6000:
            return "ERROR: content must be 1-6000 characters"
        if SECRET.search(content):
            return "ERROR: content looks like it contains a key; remove it"
        DIR.mkdir(parents=True, exist_ok=True)
        existed = path.is_file()
        path.write_text(content + "\n")
        return ("updated skill: " if existed else "saved skill: ") + name
    if action == "delete":
        if not path.is_file():
            return "ERROR: no such skill"
        path.unlink()
        return "deleted skill: " + name
    return "ERROR: unknown action"
