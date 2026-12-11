"""Skill learning gate (AVA phase 1).

AVA may PROPOSE a skill from a verified, successful task. The proposal waits in
~/.ava/skills_pending/ until YOU approve it. Nothing learned is activated by itself.

  ava-skills pending [name]     list proposals / show one
  ava-skills approve <name>     activate a proposal (asks you first; --yes skips the question)
  ava-skills reject <name>      throw it away (the same text is never proposed again)
  ava-skills info <name>        version, source, permissions, test results
  ava-skills disable <name>     hide a skill from AVA without deleting it
  ava-skills enable <name>
  ava-skills approval on|off|status

Permissions and requirements are computed by AVA from the skill's shell blocks.
What a skill says about itself is never trusted; every tool call still goes through
the normal approval rules.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

from . import config
from .cronlib import HOME

PENDING = HOME / "skills_pending"
META = HOME / "skill_meta"
REJECTED = META / "_rejected.json"
MAX_PENDING = 20
DUP_LIMIT = 0.8
RISK = {"safe": "low", "ask": "medium", "danger": "high"}
ORDER = ["low", "medium", "high"]
BLOCK = re.compile(r"```(?:sh|bash|shell)\n(.*?)```", re.S)


def _skills():
    from .tools import skills
    return skills


# ------------------------------------------------------------------ settings

def approval_required():
    """True (the safe default) unless you turned it off. AVA_SKILL_APPROVAL=off is for tests."""
    env = os.environ.get("AVA_SKILL_APPROVAL", "").strip().lower()
    if env in ("off", "0", "no"):
        return False
    if env in ("on", "1", "yes"):
        return True
    try:
        return bool((config.load().get("learning") or {}).get("approval", True))
    except Exception:
        return True


def set_approval(on):
    cfg = config.load()
    d = dict(cfg.get("learning") or {})
    d["approval"] = bool(on)
    cfg["learning"] = d
    config.save(cfg)


# ------------------------------------------------------------------ metadata files

def _mp(name):
    return META / (str(name) + ".json")


def meta(name):
    try:
        data = json.loads(_mp(name).read_text())
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    os.replace(str(tmp), str(path))


def forget_meta(name):
    try:
        _mp(name).unlink()
    except OSError:
        pass


def is_enabled(name):
    m = meta(name)
    return not (m and m.get("enabled") is False)


# ------------------------------------------------------------------ helpers

def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _hash(text):
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:16]


def _words(text):
    return set(re.findall(r"[a-z0-9]{3,}|[\u0980-\u09FF]{3,}", text.lower()))


def similarity(a, b):
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / float(len(wa | wb))


def _rejected():
    try:
        data = json.loads(REJECTED.read_text())
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _bump(version):
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)$", str(version or "").strip())
    if not m:
        return "1.0.0"
    return "%s.%s.%d" % (m.group(1), m.group(2), int(m.group(3)) + 1)


def _frontmatter_version(content):
    sk = _skills()
    m, _ = sk.parse(content)
    return str(m.get("version") or "1.0.0")


def _set_version(content, version):
    head, sep, rest = content.partition("\n---\n")
    if not sep or not head.startswith("---"):
        return content
    if re.search(r"(?m)^version:", head):
        head = re.sub(r"(?m)^version:[ \t]*.*$", "version: " + version, head, count=1)
    else:
        head += "\nversion: " + version
    return head + sep + rest


def _installed_version(name):
    m = meta(name)
    if m and m.get("version"):
        return str(m["version"])
    sk = _skills()
    try:
        return _frontmatter_version(sk.read_text(name))
    except (OSError, UnicodeError):
        return "1.0.0"


# ------------------------------------------------------------------ validation

def validate(name, content):
    """Static checks only. Returns a dict: status PASS|FAIL, checks, errors, permissions, requirements.
    functional tests are NOT run in this phase and are reported as NOT_RUN, never as PASS."""
    sk = _skills()
    from .core import permissions
    errors, checks = [], []

    def check(label, ok, why=""):
        checks.append({"check": label, "ok": bool(ok)})
        if not ok:
            errors.append("%s: %s" % (label, why) if why else label)

    check("name is a safe slug", bool(sk.SLUG.match(str(name))), "use a short slug like fix-pip-error")
    text = str(content or "").strip()
    check("size 1-%d chars" % sk.MAX_CHARS, 0 < len(text) <= sk.MAX_CHARS, "wrong size")
    fm, body = sk.parse(text)
    check("frontmatter has name and description", bool(fm) and bool(str(fm.get("description", "")).strip()))
    check("frontmatter name matches", str(fm.get("name", name)).strip() == str(name))
    check("has instructions", bool(body.strip()))
    why = sk.scan(text)
    check("safety scan (keys, curl|sh, injection)", not why, why)
    blocks = BLOCK.findall(text)
    bad_syntax = ""
    for code in blocks:
        try:
            r = subprocess.run(["sh", "-n"], input=code, capture_output=True, text=True, timeout=10)
            if r.returncode:
                bad_syntax = r.stderr.strip()[:120]
                break
        except (OSError, subprocess.TimeoutExpired) as e:
            bad_syntax = str(e)[:120]
            break
    check("shell blocks have valid syntax", not bad_syntax, bad_syntax)

    level, shown, blocked = "low", [], []
    for code in blocks:
        for line in code.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            lv, _ = permissions.classify_shell(line)
            if lv == "deny":
                blocked.append(line[:80])
            else:
                risk = RISK.get(lv, "medium")
                if ORDER.index(risk) > ORDER.index(level):
                    level = risk
            if len(shown) < 20:
                shown.append(line[:100])
    check("no blocked commands", not blocked, "; ".join(blocked[:3]))

    ava = sk._ava_meta(fm) if fm else {}
    req = sorted(set(sk._lst(ava.get("requires_tools")) + (["shell"] if blocks else [])))
    return {"status": "FAIL" if errors else "PASS", "checks": checks, "errors": errors,
            "functional": "NOT_RUN", "time": _now(),
            "permissions": {"max_risk": level, "shell_commands": shown},
            "requirements": req}


# ------------------------------------------------------------------ proposals

def _pdir(name):
    return PENDING / name


def pending_names():
    if not PENDING.is_dir():
        return []
    return sorted(p.name for p in PENDING.iterdir() if (p / "SKILL.md").is_file())


def _read_pending(name):
    p = _pdir(name) / "SKILL.md"
    return p.read_text() if p.is_file() else None


def stage(name, content, task="", source="experience"):
    """Put a proposed skill in the waiting room. Returns (ok, message). Never activates anything."""
    sk = _skills()
    name = str(name or "").strip().lower()
    if not sk.SLUG.match(name):
        return False, "bad skill name"
    content = str(content or "").strip()
    result = validate(name, content)
    if result["status"] != "PASS":
        return False, "rejected (%s)" % "; ".join(result["errors"])[:200]
    h = _hash(content)
    if h in _rejected():
        return False, "you rejected this exact skill before"
    if len(pending_names()) >= MAX_PENDING and name not in pending_names():
        return False, "too many proposals waiting; review them: ava-skills pending"
    for other in sk.names():
        if other == name:
            try:
                if _hash(sk.read_text(other)) == h:
                    return False, "no change: skill already exists"
            except (OSError, UnicodeError):
                pass
            continue
        try:
            if similarity(content, sk.read_text(other)) >= DUP_LIMIT:
                return False, "duplicate of existing skill '%s'" % other
        except (OSError, UnicodeError):
            continue
    for other in pending_names():
        if other != name and similarity(content, _read_pending(other) or "") >= DUP_LIMIT:
            return False, "duplicate of waiting proposal '%s'" % other
    try:
        from . import memorydb
        task = memorydb._clean(task)
    except Exception:
        pass
    d = _pdir(name)
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(content + "\n")
    replaces = sk.path(name) is not None
    _save_json(d / "meta.json", {
        "name": name, "description": str(sk.parse(content)[0].get("description", ""))[:120],
        "status": "pending", "created": _now(), "source": "%s: %s" % (source, " ".join(str(task).split())[:160]),
        "replaces_existing": replaces, "content_hash": h,
        "requirements": result["requirements"], "permissions": result["permissions"],
        "test_results": {"validation": result["status"], "functional": result["functional"],
                         "checks": result["checks"], "time": result["time"]}})
    return True, "proposed skill '%s' (waiting for your approval)" % name


def approve(name):
    """Activate a proposal. Re-validates first; rolls back if anything fails."""
    sk = _skills()
    name = str(name).strip().lower()
    if not sk.SLUG.match(name):
        return False, "bad skill name"
    content = _read_pending(name)
    if content is None:
        return False, "no waiting proposal named '%s'" % name
    result = validate(name, content)
    if result["status"] != "PASS":
        return False, "no longer valid: " + "; ".join(result["errors"])[:200]
    had, prev = sk.path(name) is not None, sk.prev_version(name)
    version = _bump(_installed_version(name)) if had else _frontmatter_version(content)
    ok, msg = sk.write(name, _set_version(content, version), "auto", "upsert")
    if not ok:
        return False, msg
    why = sk.problems(name)
    if why:
        sk.rollback(name, had, prev)
        return False, "failed final check and was rolled back: " + why
    old = meta(name) or {}
    pm = {}
    try:
        pm = json.loads((_pdir(name) / "meta.json").read_text())
    except (OSError, ValueError):
        pass
    pm.update({"name": name, "status": "approved", "enabled": True, "version": version,
               "approved": _now(), "created": old.get("created") or pm.get("created") or _now(),
               "test_results": {"validation": result["status"], "functional": result["functional"],
                                "checks": result["checks"], "time": result["time"]},
               "requirements": result["requirements"], "permissions": result["permissions"]})
    _save_json(_mp(name), pm)
    shutil.rmtree(str(_pdir(name)), ignore_errors=True)
    return True, "approved: %s (version %s)" % (name, version)


def reject(name):
    name = str(name).strip().lower()
    content = _read_pending(name)
    if content is None:
        return False, "no waiting proposal named '%s'" % name
    rej = _rejected()
    rej.append(_hash(content))
    _save_json(REJECTED, rej[-200:])
    shutil.rmtree(str(_pdir(name)), ignore_errors=True)
    return True, "rejected and removed: " + name


def set_enabled(name, flag):
    sk = _skills()
    name = str(name).strip().lower()
    if sk.path(name) is None:
        return False, "no such skill"
    m = meta(name) or {"name": name, "status": "approved", "source": "manual or older skill",
                       "version": _installed_version(name), "created": _now()}
    m["enabled"] = bool(flag)
    _save_json(_mp(name), m)
    return True, "%s: %s" % ("enabled" if flag else "disabled", name)


def info(name):
    sk = _skills()
    name = str(name).strip().lower()
    if sk.path(name) is None:
        return None
    m = meta(name) or {"status": "approved", "source": "manual or older skill (no record)",
                       "created": "unknown", "test_results": {"validation": "NOT_RUN", "functional": "NOT_RUN"}}
    out = dict(m)
    out.setdefault("name", name)
    out["version"] = m.get("version") or _installed_version(name)
    out["enabled"] = m.get("enabled", True)
    return out


def stage_reply(parsed, task):
    """Used by evolve: parsed is (name, content) or None. Returns (name_or_None, message)."""
    if not parsed:
        return None, ""
    ok, msg = stage(parsed[0], parsed[1], task)
    return (parsed[0] if ok else None), msg


# ------------------------------------------------------------------ command line

def _show_info(i):
    t = i.get("test_results") or {}
    p = i.get("permissions") or {}
    print("name:         %s" % i["name"])
    print("status:       %s%s" % (i.get("status"), "" if i.get("enabled", True) else " (DISABLED)"))
    print("version:      %s" % i.get("version"))
    print("created:      %s" % i.get("created"))
    print("source:       %s" % i.get("source"))
    print("requires:     %s" % (", ".join(i.get("requirements") or []) or "-"))
    print("risk:         %s" % p.get("max_risk", "unknown"))
    for c in (p.get("shell_commands") or [])[:8]:
        print("  runs: %s" % c)
    print("tests:        validation=%s, functional=%s" % (t.get("validation", "NOT_RUN"), t.get("functional", "NOT_RUN")))


def main(a):
    c = a[0] if a else ""
    if c == "pending":
        if len(a) == 1:
            names = pending_names()
            for n in names:
                try:
                    m = json.loads((_pdir(n) / "meta.json").read_text())
                except (OSError, ValueError):
                    m = {}
                print("%s [risk %s]: %s" % (n, (m.get("permissions") or {}).get("max_risk", "?"), m.get("description", "")))
            if not names:
                print("(no proposals waiting)")
            else:
                print("\nshow: ava-skills pending <name>   approve: ava-skills approve <name>   reject: ava-skills reject <name>")
            return 0
        text = _read_pending(a[1])
        if text is None:
            print("ERROR: no waiting proposal named '%s'" % a[1])
            return 1
        print(text)
        return 0
    if c == "approve" and len(a) >= 2:
        text = _read_pending(a[1].lower())
        if text is None:
            print("ERROR: no waiting proposal named '%s'" % a[1])
            return 1
        if "--yes" not in a:
            r = validate(a[1].lower(), text)
            print(text)
            print("\nrisk: %s   requires: %s   validation: %s" % (
                r["permissions"]["max_risk"], ", ".join(r["requirements"]) or "-", r["status"]))
            try:
                ok = input("Activate this skill? [y/N]: ").strip().lower() in ("y", "yes")
            except EOFError:
                ok = False
            if not ok:
                print("not approved; it is still waiting")
                return 1
        ok, msg = approve(a[1])
        print(msg if ok else "ERROR: " + msg)
        return 0 if ok else 1
    if c == "reject" and len(a) == 2:
        ok, msg = reject(a[1])
        print(msg if ok else "ERROR: " + msg)
        return 0 if ok else 1
    if c in ("enable", "disable") and len(a) == 2:
        ok, msg = set_enabled(a[1], c == "enable")
        print(msg if ok else "ERROR: " + msg)
        return 0 if ok else 1
    if c == "info" and len(a) == 2:
        i = info(a[1])
        if i is None:
            print("ERROR: no such skill")
            return 1
        _show_info(i)
        return 0
    if c == "approval":
        want = a[1] if len(a) > 1 else "status"
        if want == "status":
            print("skill approval: %s" % ("ON (AVA only proposes skills)" if approval_required() else "OFF"))
            return 0
        if want == "on":
            set_approval(True)
            print("skill approval: ON")
            return 0
        if want == "off":
            try:
                ok = input("AVA will then save learned skills by itself. Type OFF to confirm: ").strip() == "OFF"
            except EOFError:
                ok = False
            if not ok:
                print("Not confirmed. Approval stays ON.")
                return 1
            set_approval(False)
            print("skill approval: OFF")
            return 0
    print("usage: ava-skills pending [name] | approve <name> [--yes] | reject <name> | info <name> | "
          "enable <name> | disable <name> | approval on|off|status")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
