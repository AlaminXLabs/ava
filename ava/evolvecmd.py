"""ava-evolve: see, check, test and undo what AVA taught itself. Every result is real."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

USAGE = (
    "ava-evolve              status: lessons and auto skills\n"
    "ava-evolve list         auto-learned skills\n"
    "ava-evolve show <name>  print one skill\n"
    "ava-evolve check        validate every skill and tool (real check)\n"
    "ava-evolve undo <name>  put back the previous version of a skill (or delete a new one)\n"
    "ava-evolve delete <name>  delete one auto skill\n"
    "ava-evolve test         full end-to-end test of self-improvement, in a throw-away folder"
)


def _auto_names():
    from .tools import skills
    return [n for n in skills.names() if n.startswith("auto-")]


def _lessons():
    from . import evolve
    if not evolve.LOG.is_file():
        return []
    out = []
    for line in evolve.LOG.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def cmd_status():
    from .cronlib import HOME
    from .tools import skills
    ls = _lessons()
    learned = [x for x in ls if x.get("skill")]
    print("AVA home        :", HOME)
    print("auto skills     :", len(_auto_names()))
    print("all skills      :", len(skills.names()))
    print("lessons tried   : %d (%d saved a skill)" % (len(ls), len(learned)))
    for x in ls[-5:]:
        print("  %s  %-14s  %s" % (x.get("time", "?"), x.get("skill") or "(nothing saved)",
                                   str(x.get("task", ""))[:50]))
    if not ls:
        print("No lessons yet. AVA learns only when a task fails first and then works.")
    return 0


def cmd_list():
    from .tools import skills
    names = _auto_names()
    if not names:
        print("(no auto-learned skills yet)")
    for n in names:
        first = (skills.DIR / (n + ".md")).read_text().strip().splitlines()[:1]
        bak = " [has previous version]" if (skills.DIR / (n + ".bak")).is_file() else ""
        print("%s: %s%s" % (n, first[0][:70] if first else "", bak))
    return 0


def cmd_show(name):
    from .tools import skills
    out = skills.run({"action": "read", "name": name})
    print(out)
    return 1 if out.startswith("ERROR") else 0


def cmd_check():
    from .tools import selftest
    out = selftest.run({"action": "all"})
    print(out)
    return 1 if "problems: 0" not in out else 0


def cmd_delete(name):
    from .tools import skills
    if not name.startswith("auto-"):
        print("ERROR: only auto-* skills can be deleted here")
        return 1
    out = skills.run({"action": "delete", "name": name})
    bak = skills.DIR / (name + ".bak")
    if bak.is_file():
        bak.unlink()
    print(out)
    return 1 if out.startswith("ERROR") else 0


def cmd_undo(name):
    from .tools import skills
    if not name.startswith("auto-"):
        print("ERROR: only auto-* skills can be undone here")
        return 1
    path, bak = skills.DIR / (name + ".md"), skills.DIR / (name + ".bak")
    if bak.is_file():
        path.write_text(bak.read_text())
        bak.unlink()
        print("restored previous version of " + name)
        return 0
    if path.is_file():
        print("no previous version; use: ava-evolve delete " + name)
        return 1
    print("ERROR: no such skill")
    return 1


# ---------------------------------------------------------------- self test

def _selftest():
    """Runs in a child process whose AVA_HOME is a temp folder. Real code, scripted model."""
    from .core.agent import Agent, build_system_prompt
    from . import evolve
    from .tools import skills, selftest

    results = []

    def check(name, ok, detail=""):
        results.append(bool(ok))
        print("%-6s %-34s %s" % ("[PASS]" if ok else "[FAIL]", name, str(detail)[:110]))

    def make_agent(replies, events):
        it = iter(replies)

        def chat(_msgs):
            r = next(it)
            if isinstance(r, Exception):
                raise r
            return r
        return Agent("k", "m", approver=lambda *a: True, on_event=events.append,
                     chat_fn=chat, sleep=lambda s: None)

    GOOD = ("NAME: list-root\nList folders safely\n1. Run `ls /` first.\n"
            "2. Do not use /ava_missing_dir.\n```sh\nls /\n```")

    # 1 fail -> success -> skill saved
    ev = []
    a = make_agent(['<tool>{"name":"shell","args":{"command":"exit 3"}}</tool>',
                    '<tool>{"name":"shell","args":{"command":"echo ava_ok"}}</tool>',
                    "Listed the folders.", GOOD], ev)
    answer = a.say("list the folders")
    text = "\n".join(ev)
    check("shell really failed then worked", "exit=3" in text and "exit=0" in text, text[:200])
    check("answer returned unchanged", answer == "Listed the folders.", answer)
    f = skills.DIR / "auto-list-root.md"
    check("skill file written to disk", f.is_file() and "ls /" in f.read_text())
    check("lesson logged", any(x.get("skill") == "auto-list-root" for x in _lessons()))
    check("agent said it learned", "learned: saved skill auto-list-root" in text)
    check("next run's prompt contains skill", "auto-list-root" in build_system_prompt("en"))
    ok, bad = selftest._check_skills()
    check("saved skills validate", ok >= 1 and not bad, bad)

    # 2 success without any failure -> nothing learned
    before = skills.names()
    ev = []
    a = make_agent(['<tool>{"name":"shell","args":{"command":"echo ava_ok"}}</tool>', "Done listing."], ev)
    a.say("list again")
    check("no failure -> nothing learned", skills.names() == before)

    # 3 never gave up (last step failed) -> nothing learned
    ev = []
    a = make_agent(['<tool>{"name":"shell","args":{"command":"exit 3"}}</tool>',
                    "I could not do it."], ev)
    a.say("list the missing folder")
    check("still failing -> nothing learned", skills.names() == before)

    # 4 outside content is never learned from
    log = [("shell", "x", "exit=1 boom"), ("web", "x", "page text"), ("shell", "x", "exit=0 ok")]
    check("web content never learned from", evolve.worth_learning(log, "ok") is False)
    log = [("shell", "x", "exit=1 boom"), ("shell", "x", "exit=0 ok")]
    check("fail then success is learnable", evolve.worth_learning(log, "ok") is True)

    # 5 model says SKIP
    check("SKIP saves nothing", evolve.save_skill("SKIP") is None)

    # 6 secrets rejected
    secret = "sk-or-v1-" + "a" * 30
    r = evolve.save_skill("NAME: leaky\nTitle\n1. use key %s" % secret)
    check("skill with a key rejected", r is None and not (skills.DIR / "auto-leaky.md").exists())

    # 7 broken shell block rejected and rolled back
    r = evolve.save_skill("NAME: broken\nTitle\n```sh\nif then fi (\n```")
    check("bad shell syntax rejected", r is None and not (skills.DIR / "auto-broken.md").exists())

    # 8 improvement keeps a backup; a bad improvement keeps the old text
    new = GOOD.replace("Do not use", "Never use")
    r = evolve.save_skill(new)
    check("improved skill saved + .bak", r == "auto-list-root" and
          (skills.DIR / "auto-list-root.bak").is_file() and "Never use" in f.read_text())
    r = evolve.save_skill("NAME: list-root\nT\n```sh\nif then fi (\n```")
    check("bad update restores old text", r is None and "Never use" in f.read_text())

    # 9 hand-made skills are never overwritten
    skills.run({"action": "save", "name": "my-own", "content": "mine\n1. keep"})
    r = evolve.save_skill("NAME: my-own\nT\n1. overwrite")
    check("hand-made skill untouched", r == "auto-my-own" and
          "keep" in (skills.DIR / "my-own.md").read_text())

    # 10 a failing model never breaks the user's answer
    ev = []
    a = make_agent(['<tool>{"name":"shell","args":{"command":"exit 3"}}</tool>',
                    '<tool>{"name":"shell","args":{"command":"echo ava_ok"}}</tool>',
                    "All good.", RuntimeError("model down")], ev)
    check("learn error keeps answer", a.say("again") == "All good.")

    # 11 CLI undo / delete
    check("undo restores previous", cmd_undo("auto-list-root") == 0 and "Do not use" in f.read_text())
    check("delete removes skill", cmd_delete("auto-list-root") == 0 and not f.exists())

    passed = sum(results)
    print("\nResult: %d passed, %d FAILED" % (passed, len(results) - passed))
    return 0 if passed == len(results) else 1


def cmd_test():
    print("Self-improvement test. Real code and a real shell run in a throw-away folder;")
    print("only the AI model's replies are scripted (a live model cannot be forced to fail on cue).\n")
    tmp = tempfile.mkdtemp(prefix="ava-evolve-test-")
    try:
        env = dict(os.environ, AVA_HOME=tmp)
        p = subprocess.run([sys.executable, "-m", "ava.evolvecmd", "--selftest"], env=env)
        return p.returncode
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["--selftest"]:
        return _selftest()
    if not a or a[0] == "status":
        return cmd_status()
    if a[0] == "list":
        return cmd_list()
    if a[0] == "check":
        return cmd_check()
    if a[0] == "test":
        return cmd_test()
    if len(a) == 2 and a[0] == "show":
        return cmd_show(a[1])
    if len(a) == 2 and a[0] == "delete":
        return cmd_delete(a[1])
    if len(a) == 2 and a[0] == "undo":
        return cmd_undo(a[1])
    print(USAGE)
    return 1


if __name__ == "__main__":
    sys.exit(main())
