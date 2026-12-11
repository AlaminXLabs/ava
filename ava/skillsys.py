"""Skills & tools system: AVA finds saved skills for each task by itself, and you can
create, test, search and remove skills and tools from the command line (ava-skills)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

WORD = re.compile(r"[^\W_]{3,}", re.U)
MAX_PER_SKILL = 1500


def _words(text):
    return set(w.lower() for w in WORD.findall(str(text)))


def find(task, limit=2):
    """Saved skills that fit the task, best first: [(score, name, text)]. Needs 2+ shared words,
    or a word of the task inside the skill's name."""
    from .tools import skills
    want = _words(task)
    if not want:
        return []
    out = []
    for name in skills.names():
        try:
            text = (skills.DIR / (name + ".md")).read_text()
        except (OSError, UnicodeError):
            continue
        in_name = want & _words(name.replace("-", " ").replace("_", " "))
        score = len(want & _words(text)) + 3 * len(in_name)
        if score >= 2 and (in_name or score >= 3):
            out.append((score, name, text))
    out.sort(key=lambda x: (-x[0], x[1]))
    return out[:limit]


def context_for(task):
    """Text added to the model's instructions so saved skills are used without being asked."""
    hits = find(task)
    if not hits:
        return ""
    parts = ["SAVED SKILLS THAT MAY HELP WITH THIS TASK (written earlier; check they still fit):"]
    for _, name, text in hits:
        parts.append("--- skill %s ---\n%s" % (name, text.strip()[:MAX_PER_SKILL]))
    return "\n".join(parts)


# ------------------------------------------------------------------ commands

def _read_stdin(what):
    if sys.stdin.isatty():
        print("Paste the %s, then press Ctrl+D on a new line:" % what)
    return sys.stdin.read()


def cmd_list():
    from .tools import REGISTRY, skills, maketool
    REGISTRY.refresh()
    print("SKILLS (%d)" % len(skills.names()))
    for n in skills.names():
        first = (skills.DIR / (n + ".md")).read_text().strip().splitlines()[:1]
        kind = "auto" if n.startswith("auto-") else "hand"
        print("  [%s] %s: %s" % (kind, n, first[0][:60] if first else ""))
    mine = sorted(p.stem for p in maketool.DIR.glob("*.py")) if maketool.DIR.is_dir() else []
    print("\nYOUR TOOLS (%d)" % len(mine))
    for n in mine:
        err = REGISTRY.errors.get(n)
        print("  [%s] %s%s" % ("BROKEN" if err else "ok", n, ": " + err if err else ""))
    return 0


def cmd_show(kind, name):
    from .tools import skills, maketool
    if kind == "skill":
        out = skills.run({"action": "read", "name": name})
    else:
        p = maketool.DIR / (name + ".py")
        out = p.read_text() if p.is_file() else "ERROR: no such tool"
    print(out)
    return 1 if out.startswith("ERROR") else 0


def cmd_search(words):
    hits = find(" ".join(words), limit=10)
    if not hits:
        print("(no matching skill)")
    for score, name, _ in hits:
        print("%s  (match %d)" % (name, score))
    return 0


def cmd_add_skill(name):
    from .tools import skills
    out = skills.run({"action": "save", "name": name.lower(), "content": _read_stdin("skill text")})
    print(out)
    if out.startswith("ERROR"):
        return 1
    from .tools import selftest
    bad = [b for b in selftest._check_skills()[1] if b.startswith("skill %s:" % name.lower())]
    if bad:
        skills.run({"action": "delete", "name": name.lower()})
        print("REJECTED and removed: " + bad[0])
        return 1
    return 0


def cmd_add_tool(name):
    from .tools import maketool
    out = maketool.run({"action": "create", "name": name.lower(), "code": _read_stdin("tool code")})
    print(out)
    return 1 if out.startswith("ERROR") else 0


def cmd_test_tool(name, args_json, expect=""):
    from .tools import selftest
    try:
        targs = json.loads(args_json) if args_json else {}
    except ValueError:
        print("ERROR: args must be JSON, for example '{\"x\": 1}'")
        return 1
    out = selftest.run({"action": "tool", "name": name, "args": targs, "expect": expect})
    print(out)
    return 0 if out.startswith("TEST PASSED") else 1


def cmd_delete(kind, name):
    from .tools import skills, maketool
    if kind == "skill":
        out = skills.run({"action": "delete", "name": name})
    else:
        out = maketool.run({"action": "delete", "name": name})
    print(out)
    return 1 if out.startswith("ERROR") else 0


def cmd_check():
    from .tools import selftest
    out = selftest.run({"action": "all"})
    print(out)
    return 0 if "problems: 0" in out else 1


# ------------------------------------------------------------------ self test

def _selftest():
    from .core.agent import Agent, build_system_prompt
    from . import tools
    from .tools import skills, maketool

    results = []

    def check(name, ok, detail=""):
        results.append(bool(ok))
        print("%-6s %-36s %s" % ("[PASS]" if ok else "[FAIL]", name, str(detail)[:110]))

    # skills: create / validate / reject
    out = skills.run({"action": "save", "name": "fix-pip-error",
                      "content": "Fix pip install errors\n1. Run `pip install --upgrade pip` first.\n"
                                 "2. Then retry the pip install command."})
    check("skill created on disk", out.startswith("saved") and (skills.DIR / "fix-pip-error.md").is_file(), out)
    check("skill with a key rejected",
          skills.run({"action": "save", "name": "leak", "content": "key sk-or-v1-" + "a" * 30}).startswith("ERROR"))
    check("bad skill name rejected",
          skills.run({"action": "save", "name": "Bad Name!", "content": "x"}).startswith("ERROR"))

    # skills: found by themselves for a matching task, and not for an unrelated one
    skills.run({"action": "save", "name": "cook-rice", "content": "Cook rice\n1. Wash rice\n2. Boil water"})
    hit = [n for _, n, _ in find("my pip install fails with an error")]
    check("matching skill found for task", hit[:1] == ["fix-pip-error"], hit)
    check("unrelated task finds nothing", find("what is the weather today") == [])
    check("context text built", "fix-pip-error" in context_for("pip install error please fix"))

    # tools: create / reject / use / list / delete
    code = ('NAME = "word_count"\nDESCRIPTION = \'count words. args: {"text": "<string>"}\'\n'
            'def run(args, cwd=None):\n    return "words=%d" % len(str(args.get("text", "")).split())\n')
    out = maketool.run({"action": "create", "name": "word_count", "code": code})
    check("tool created and loaded", "ready to use" in out, out)
    check("tool appears in agent prompt", "word_count" in build_system_prompt("en"))
    check("broken python rejected",
          maketool.run({"action": "create", "name": "bad_one", "code": "def run(:\n"}).startswith("ERROR"))
    check("wrong NAME rejected, file removed",
          maketool.run({"action": "create", "name": "wrongname",
                        "code": code}).startswith("ERROR") and not (maketool.DIR / "wrongname.py").exists())
    check("reserved name rejected",
          maketool.run({"action": "create", "name": "shell", "code": code}).startswith("ERROR"))
    check("tool test passes", cmd_test_tool("word_count", '{"text": "a b c"}', "words=3") == 0)
    check("tool test fails when output differs", cmd_test_tool("word_count", '{"text": "a b"}', "words=9") == 1)

    # the agent really calls the new tool and gets the real result back
    seen = []
    replies = iter(['<tool>{"name":"word_count","args":{"text":"one two three four"}}</tool>',
                    "It has 4 words."])
    a = Agent("k", "m", approver=lambda *x: True, on_event=seen.append,
              chat_fn=lambda m: seen.append("PROMPT_HAS_SKILL" if "fix-pip-error" in m[0]["content"] else "NO_SKILL_IN_PROMPT")
              or next(replies), sleep=lambda s: None)
    a.say("count the words please, and my pip install error too")
    text = "\n".join(seen)
    check("agent used the new tool for real", "words=4" in text, text[-100:])
    check("agent got the matching skill itself", "PROMPT_HAS_SKILL" in text)

    # listing and cleanup
    cmd_list()
    check("delete tool", cmd_delete("tool", "word_count") == 0 and not (maketool.DIR / "word_count.py").exists())
    check("deleted tool gone from agent", tools.REGISTRY.get("word_count") is None)
    check("delete skill", cmd_delete("skill", "fix-pip-error") == 0 and not (skills.DIR / "fix-pip-error.md").exists())

    p = sum(results)
    print("\nResult: %d passed, %d FAILED" % (p, len(results) - p))
    return 0 if p == len(results) else 1


def cmd_test():
    print("Skills & tools test: real files, real tool loading, real agent loop in a throw-away folder.")
    print("Only the AI model's replies are scripted.\n")
    tmp = tempfile.mkdtemp(prefix="ava-skills-test-")
    try:
        p = subprocess.run([sys.executable, "-m", "ava.skillsys", "--selftest"],
                           env=dict(os.environ, AVA_HOME=tmp))
        return p.returncode
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


USAGE = (
    "ava-skills list                       all skills and your own tools\n"
    "ava-skills show skill|tool <name>     print one\n"
    "ava-skills search <words>             which skills fit a task\n"
    "ava-skills add-skill <name>           create a skill (text from stdin)\n"
    "ava-skills add-tool <name>            create a tool (python code from stdin)\n"
    "ava-skills test-tool <name> ['{json args}'] [expect]\n"
    "ava-skills delete skill|tool <name>\n"
    "ava-skills check                      validate every skill and tool\n"
    "ava-skills test                       full end-to-end test"
)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["--selftest"]:
        return _selftest()
    c = a[0] if a else ""
    if c == "list" or not a:
        return cmd_list()
    if c == "test":
        return cmd_test()
    if c == "check":
        return cmd_check()
    if c == "search" and len(a) >= 2:
        return cmd_search(a[1:])
    if c in ("show", "delete") and len(a) == 3 and a[1] in ("skill", "tool"):
        return cmd_show(a[1], a[2]) if c == "show" else cmd_delete(a[1], a[2])
    if c == "add-skill" and len(a) == 2:
        return cmd_add_skill(a[1])
    if c == "add-tool" and len(a) == 2:
        return cmd_add_tool(a[1])
    if c == "test-tool" and len(a) >= 2:
        return cmd_test_tool(a[1], a[2] if len(a) > 2 else "", a[3] if len(a) > 3 else "")
    print(USAGE)
    return 1


if __name__ == "__main__":
    sys.exit(main())
