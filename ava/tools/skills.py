"""Skills, Hermes-style: one folder per skill with a SKILL.md (frontmatter + steps),
optional references/ templates/ scripts/ examples/ assets/. The model sees only a short
index (name + description) and loads the rest on demand (progressive disclosure)."""
import re
import shutil
import subprocess
import sys

from ..cronlib import HOME

NAME = "skills"
DESCRIPTION = (
    'Skills = saved, reusable procedures. args: {"action": "list"|"view"|"create"|"patch"|"edit"|'
    '"delete"|"write_file"|"remove_file", "name": "<slug>", "path": "<supporting file, with view>", '
    '"content": "<full SKILL.md, or plain steps>", "category": "<optional>", '
    '"old_string": "<exact text>", "new_string": "<replacement>", '
    '"file_path": "references/x.md", "file_content": "<text>"}. '
    'view loads one skill (level 1), view with path loads one supporting file (level 2). '
    'BEFORE a task, check the skills index below; if one fits, view it first and follow it. '
    'AFTER a task that needed 5 or more tool calls, hit errors you then fixed, or was corrected by the user, '
    'create a skill (frontmatter name/description/version, then sections When to Use, Procedure, Pitfalls, '
    'Verification). To fix or improve an existing skill use patch (small exact change), not create. '
    'Never put keys or passwords in a skill.'
)
DIR = HOME / "skills"
SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{1,40}$")
CATSLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,30}$")
MAX_CHARS = 20000
SUBDIRS = ("references", "templates", "scripts", "examples", "assets")
SECRET = re.compile(r"sk-or-v1-[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}")
UNSAFE = (
    (re.compile(r"(curl|wget)[^\n|]*\|\s*(sudo\s+)?(sh|bash|python3?)\b", re.I), "pipes a download into a shell"),
    (re.compile(r"base64\s+(-d|--decode)[^\n]*\|\s*(sh|bash)\b", re.I), "runs decoded hidden code"),
    (re.compile(r"\brm\s+(-\S+\s+)*(/|~|\$home|\"\$home\")(\s|$)", re.I), "deletes the whole home or root folder"),
    (re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I), "tries to override AVA's rules"),
    (re.compile(r"\.ava/(config|keys)|\.ava\\\\config", re.I), "reads AVA's key file"),
)


def _s(args, key):
    return str(args.get(key, "")).strip()


# ------------------------------------------------------------------ frontmatter

def _scalar(v):
    v = v.strip()
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        return [_scalar(x) for x in inner.split(",") if x.strip()] if inner else []
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def _block(lines):
    items = [(len(l) - len(l.lstrip(" ")), l.strip()) for l in lines
             if l.strip() and not l.strip().startswith("#")]

    def parse(i, indent):
        if i < len(items) and items[i][1].startswith("- "):
            out = []
            while i < len(items) and items[i][0] >= indent and items[i][1].startswith("- "):
                out.append(_scalar(items[i][1][2:]))
                i += 1
            return out, i
        out = {}
        while i < len(items) and items[i][0] == indent and not items[i][1].startswith("- "):
            k, _, v = items[i][1].partition(":")
            k, v = k.strip(), v.strip()
            i += 1
            if v:
                out[k] = _scalar(v)
            elif i < len(items) and (items[i][0] > indent or
                                     (items[i][0] == indent and items[i][1].startswith("- "))):
                out[k], i = parse(i, items[i][0])
            else:
                out[k] = ""
        return out, i

    if not items:
        return {}
    res, _ = parse(0, items[0][0])
    return res if isinstance(res, dict) else {}


def parse(text):
    """-> (meta dict, body). meta is {} when there is no frontmatter."""
    m = re.match(r"---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)(.*)", text, re.S)
    if not m:
        return {}, text
    return _block(m.group(1).splitlines()), m.group(2)


def _ava_meta(meta):
    md = meta.get("metadata")
    if not isinstance(md, dict):
        return {}
    for key in ("ava", "hermes"):  # skills written for Hermes Agent work here too
        if isinstance(md.get(key), dict):
            return md[key]
    return {}


def make_content(name, description, body, category=None):
    desc = " ".join(str(description).replace('"', "'").split())[:60] or name
    lines = ["---", "name: " + name, 'description: "%s"' % desc, "version: 1.0.0"]
    if category:
        lines += ["metadata:", "  ava:", "    category: " + category]
    return "\n".join(lines) + "\n---\n" + str(body).strip() + "\n"


# ------------------------------------------------------------------ files

def _walk():
    out = {}
    if not DIR.is_dir():
        return out
    for p in sorted(DIR.rglob("SKILL.md")):
        rel = p.relative_to(DIR).parts
        if len(rel) < 2 or any(x.startswith(".") for x in rel):
            continue
        out.setdefault(p.parent.name, p)
    for p in sorted(DIR.glob("*.md")):
        out.setdefault(p.stem, p)
    return out


def names():
    return sorted(_walk())


def path(name):
    return _walk().get(str(name))


def is_legacy(p):
    return p.name != "SKILL.md"


def read_text(name):
    p = path(name)
    if p is None:
        raise FileNotFoundError(name)
    return p.read_text()


def backup_path(name):
    p = path(name)
    if p is None:
        return None
    return p.with_suffix(".bak") if is_legacy(p) else p.with_name("SKILL.md.prev")


def restore(name):
    p, b = path(name), backup_path(name)
    if p is None or b is None or not b.is_file():
        return False
    p.write_text(b.read_text())
    b.unlink()
    return True


def prev_version(name):
    b = backup_path(name)
    return b.read_text() if b is not None and b.is_file() else None


def rollback(name, had, prev):
    """Undo a write that failed a check: drop a new skill, or put the old text back
    and keep the older 'previous version' that existed before the write."""
    if not had:
        remove(name)
        return
    restore(name)
    if prev is not None:
        backup_path(name).write_text(prev)


def info(name):
    p = path(name)
    meta, body = parse(p.read_text())
    ava = _ava_meta(meta)
    first = next((l.strip("# ").strip() for l in body.splitlines() if l.strip()), "")
    cat = ava.get("category") or ""
    if not cat and not is_legacy(p) and p.parent.parent != DIR:
        cat = p.parent.parent.name
    return {"name": name, "description": str(meta.get("description") or first)[:120],
            "category": cat or "general", "meta": meta, "body": body, "legacy": is_legacy(p)}


def problems(name):
    """'' if the skill is fine, else a short reason (used by checks and by self-learning)."""
    try:
        text = read_text(name)
    except (OSError, UnicodeError) as e:
        return str(e)[:150]
    if not text.strip():
        return "empty"
    if len(text) > MAX_CHARS + 1:
        return "too long"
    if SECRET.search(text):
        return "contains a key"
    for code in re.findall(r"```(?:sh|bash|shell)\n(.*?)```", text, re.S):
        try:
            r = subprocess.run(["sh", "-n"], input=code, capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired) as e:
            return str(e)[:150]
        if r.returncode:
            return "shell syntax error: " + r.stderr.strip()[:150]
    return ""


# ------------------------------------------------------------------ which skills are shown

def _platform():
    p = sys.platform
    return "macos" if p == "darwin" else "windows" if p.startswith("win") else "linux"


def _available():
    try:
        from . import REGISTRY
        from .. import toolsets
        REGISTRY.refresh()
        tools, sets = set(), set()
        for n, m in list(REGISTRY.items()):
            if toolsets.usable(n, m)[0]:
                tools.add(n)
                sets.add(toolsets.toolset_of(n, m))
        return tools, sets
    except Exception:
        return None, None


def _lst(v):
    return [] if not v else [str(x) for x in (v if isinstance(v, list) else [v])]


def eligible(meta, avail=None):
    plats = [x.lower() for x in _lst(meta.get("platforms"))]
    if plats and _platform() not in plats:
        return False
    tools, sets = avail if avail is not None else _available()
    if tools is None:
        return True
    ava = _ava_meta(meta)
    if any(t not in tools for t in _lst(ava.get("requires_tools"))):
        return False
    if any(t not in sets for t in _lst(ava.get("requires_toolsets"))):
        return False
    if any(t in tools for t in _lst(ava.get("fallback_for_tools"))):
        return False
    if any(t in sets for t in _lst(ava.get("fallback_for_toolsets"))):
        return False
    return True


def _enabled(name):
    try:
        from .. import skill_learning
        return skill_learning.is_enabled(name)
    except Exception:
        return True


def index():
    """Level 0: [(name, description, category)] for the skills that apply right now."""
    avail = _available()
    rows = []
    for n in names():
        try:
            i = info(n)
        except (OSError, UnicodeError):
            continue
        if eligible(i["meta"], avail) and _enabled(n):
            rows.append((n, i["description"], i["category"]))
    return rows


def prompt_block():
    rows = index()
    if not rows:
        return ("\n\nSKILLS: none saved yet. After a task that needed 5+ tool calls or fixing errors, "
                "save one with the skills tool (action create).")
    shown = rows[:80]
    text = ("\n\nSKILLS (saved procedures). If one fits the task, load it first with the skills tool "
            "(action view) and follow it:\n" + "\n".join("- %s: %s" % (n, d) for n, d, _ in shown))
    if len(rows) > len(shown):
        text += "\n(+%d more: use action list)" % (len(rows) - len(shown))
    return text


# ------------------------------------------------------------------ writing

def scan(text):
    """Returns a reason string if the text must not be saved, else ''."""
    if SECRET.search(text):
        return "content looks like it contains a key; remove it"
    for rx, why in UNSAFE:
        if rx.search(text):
            return "blocked by the safety scan (%s)" % why
    return ""


def _valid_cat(category):
    return not category or CATSLUG.match(category)


def write(name, content, category=None, mode="upsert"):
    """Create or replace SKILL.md. mode: create | edit | upsert. Returns (ok, message)."""
    name = str(name).strip().lower()
    if not SLUG.match(name):
        return False, "name must be a short slug like fix-pip-error"
    if not _valid_cat(category):
        return False, "category must be a short slug like devops"
    content = str(content or "").strip()
    if not content or len(content) > MAX_CHARS:
        return False, "content must be 1-%d characters" % MAX_CHARS
    if not content.startswith("---"):
        first = next((l.strip("# ").strip() for l in content.splitlines() if l.strip()), name)
        content = make_content(name, first, content, category).strip()
    else:
        meta, body = parse(content)
        if not meta or not str(meta.get("description", "")).strip():
            return False, "frontmatter needs at least name and description"
        if str(meta.get("name", name)).strip() != name:
            return False, "frontmatter name must be '%s'" % name
        if "name" not in meta:
            content = content.replace("---\n", "---\nname: %s\n" % name, 1)
    why = scan(content)
    if why:
        return False, why
    old = path(name)
    if mode == "create" and old is not None:
        return False, "skill '%s' already exists; use patch or edit" % name
    if old is not None:
        backup_path(name).write_text(old.read_text())
        target = old
    else:
        target = DIR / (category or "") / name / "SKILL.md" if category else DIR / name / "SKILL.md"
        target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content + "\n")
    return True, ("updated skill: " if old is not None else "saved skill: ") + name


def remove(name):
    p = path(name)
    if p is None:
        return False
    if is_legacy(p):
        p.unlink()
        b = p.with_suffix(".bak")
        if b.is_file():
            b.unlink()
    else:
        shutil.rmtree(str(p.parent), ignore_errors=True)
        cat = p.parent.parent
        if cat != DIR and cat.is_dir() and not any(cat.iterdir()):
            cat.rmdir()
    return True


def _support(name, rel):
    """Safe path of a supporting file inside a skill folder, or an error string."""
    p = path(name)
    if p is None:
        return "ERROR: no such skill"
    if is_legacy(p):
        return "ERROR: this is an old single-file skill; run: ava-skills migrate"
    rel = str(rel).strip().replace("\\", "/")
    parts = [x for x in rel.split("/") if x]
    if not parts or rel.startswith("/") or ".." in parts or parts[0] not in SUBDIRS or len(parts) < 2:
        return "ERROR: file path must be like references/notes.md (folders: %s)" % ", ".join(SUBDIRS)
    target = p.parent.joinpath(*parts)
    try:
        target.resolve().relative_to(p.parent.resolve())
    except ValueError:
        return "ERROR: file path escapes the skill folder"
    return target


def _files(name):
    p = path(name)
    if p is None or is_legacy(p):
        return []
    return sorted(str(f.relative_to(p.parent)) for f in p.parent.rglob("*")
                  if f.is_file() and f.name not in ("SKILL.md", "SKILL.md.prev"))


# ------------------------------------------------------------------ tool

def check(args):
    action = _s(args, "action")
    if action in ("list", "view", "read", "create", "save", "patch", "edit"):
        return "safe", "skill notes (text files in AVA's own folder)"
    if action == "write_file":
        if _s(args, "file_path").replace("\\", "/").startswith("scripts/"):
            return "ask", "saves a script file inside a skill"
        return "safe", "skill notes (text files in AVA's own folder)"
    if action in ("delete", "remove_file"):
        return "ask", "deletes saved skill data"
    return "deny", "unknown skills action"


def summarize(args):
    return "%s %s %s" % (_s(args, "action"), _s(args, "name"), _s(args, "file_path") or _s(args, "path"))


def run(args, cwd=None):
    action = _s(args, "action")
    name = _s(args, "name").lower()
    if action == "list":
        rows = index()
        return "\n".join("%s [%s]: %s" % (n, c, d) for n, d, c in rows) or "(no skills saved yet)"
    if not SLUG.match(name):
        return "ERROR: name must be a short slug like fix-pip-error"
    p = path(name)
    if action in ("view", "read"):
        if p is None:
            return "ERROR: no such skill"
        sub = _s(args, "path")
        if sub:
            t = _support(name, sub)
            if isinstance(t, str):
                return t
            return t.read_text()[:MAX_CHARS] if t.is_file() else "ERROR: no such file in this skill"
        text = p.read_text()[:MAX_CHARS]
        files = _files(name)
        return text + ("\n\n[supporting files: %s]" % ", ".join(files) if files else "")
    if action in ("create", "save", "edit") or (action == "patch" and args.get("content")):
        mode = "create" if action == "create" else "edit" if action in ("edit", "patch") else "upsert"
        if mode == "edit" and p is None:
            return "ERROR: no such skill"
        ok, msg = write(name, args.get("content"), _s(args, "category") or None, mode)
        return msg if ok else "ERROR: " + msg
    if action == "patch":
        if p is None:
            return "ERROR: no such skill"
        old = str(args.get("old_string", args.get("old", "")))
        new = str(args.get("new_string", args.get("new", "")))
        if not old:
            return "ERROR: old_string is required"
        sub = _s(args, "path") or _s(args, "file_path")
        if sub:
            t = _support(name, sub)
            if isinstance(t, str):
                return t
            if not t.is_file():
                return "ERROR: no such file in this skill"
            text = t.read_text()
        else:
            t, text = p, p.read_text()
        if text.count(old) != 1:
            return "ERROR: old_string must match exactly once (found %d)" % text.count(old)
        fresh = text.replace(old, new)
        if not sub:
            ok, msg = write(name, fresh, None, "edit")
            return ("patched skill: " + name) if ok else "ERROR: " + msg
        why = scan(fresh)
        if why or len(fresh) > MAX_CHARS:
            return "ERROR: " + (why or "file too long")
        t.write_text(fresh)
        return "patched file %s in skill %s" % (sub, name)
    if action == "write_file":
        t = _support(name, args.get("file_path", ""))
        if isinstance(t, str):
            return t
        body = str(args.get("file_content", ""))
        why = scan(body)
        if not body or len(body) > MAX_CHARS or why:
            return "ERROR: " + (why or "file_content must be 1-%d characters" % MAX_CHARS)
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_text(body)
        return "saved file %s in skill %s" % (_s(args, "file_path"), name)
    if action == "remove_file":
        t = _support(name, args.get("file_path", ""))
        if isinstance(t, str):
            return t
        if not t.is_file():
            return "ERROR: no such file in this skill"
        t.unlink()
        return "removed file %s from skill %s" % (_s(args, "file_path"), name)
    if action == "delete":
        return ("deleted skill: " + name) if remove(name) else "ERROR: no such skill"
    return "ERROR: unknown action"
