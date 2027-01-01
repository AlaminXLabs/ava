"""Improve AVA's code safely: develop in a staging folder, review, test, three approvals,
deploy, check, and roll back. Only the owner's /evolve commands reach this.

Terminal:  cd ~/ava && python -m ava.evolution status
"""
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import aiedits, config
from .core import codescan
from .guard3 import ALLOWED
from .providers import pool

TOP = Path(__file__).resolve().parent.parent
STAGE = Path.home() / "ava_staging"
LOCKED = ("guard3.py", "evolution.py", "ownercmd.py", "aiedits.py", "config.py", "grants.py",
          "core/permissions.py", "core/selfguard.py", "core/guards.py", "core/codescan.py")
ASK = ("You improve AVA, a Python agent running in Termux. Change requested:\n%s\n\n"
       "Answer with whole files only, each as:\nPATH: ava/...py\n```python\n...\n```\n"
       "Prefer a new tool file in ava/tools/ (module with NAME, DESCRIPTION, check(args) returning "
       "(level, reason), summarize(args), run(args, cwd=None)). Python standard library only, at most 300 lines. "
       "Never weaken approvals or safety checks, never read keys.\n%s")
BLOCK = re.compile(r"PATH:\s*(\S+)\s*\n```(?:python)?\n(.*?)\n```", re.S)


def allowed_path(rel):
    path = Path(rel)
    if path.is_absolute() or ".." in path.parts or path.parts[:1] != ("ava",) or path.suffix != ".py":
        raise ValueError("only .py files inside ava/: " + rel)
    if "/".join(path.parts[1:]) in LOCKED:
        raise ValueError("safety file, not changed this way: " + rel)
    if os.path.realpath(str(TOP / path)).startswith(os.path.realpath(str(TOP / "ava")) + os.sep):
        return "/".join(path.parts)
    raise ValueError("outside AVA: " + rel)


def load(number):
    folder = STAGE / str(int(number))
    return folder, json.loads((folder / "meta.json").read_text())


def save(folder, meta):
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))


def every():
    out = []
    for path in sorted(STAGE.glob("*/meta.json"), key=lambda p: int(p.parent.name)):
        out.append(json.loads(path.read_text()))
    return out


def fingerprint(folder, meta):
    h = hashlib.sha256()
    for rel in meta["files"]:
        h.update((folder / "files" / rel).read_bytes())
        h.update((TOP / rel).read_bytes() if (TOP / rel).exists() else b"new")
    return h.hexdigest()


def strong_model():
    for p in pool.providers(config.load()):
        if ALLOWED.search(str(p.get("model"))):
            return p
    raise ValueError("code changes need a Claude or OpenAI model; add one with: ava provider add")


def develop(request):
    """The request may name existing files (ava/x.py); their text is shown to the model."""
    shown = ""
    for rel in re.findall(r"ava/[\w/]+\.py", request)[:2]:
        rel = allowed_path(rel)
        if (TOP / rel).exists():
            shown += "\nCurrent %s:\n```python\n%s\n```" % (rel, (TOP / rel).read_text()[:40000])
    reply = str(pool._call(strong_model(), [{"role": "user", "content": ASK % (request[:2000], shown)}]))
    found = BLOCK.findall(reply)
    if not found:
        raise ValueError("the model gave no file")
    files = {allowed_path(rel): code.rstrip() + "\n" for rel, code in found[:5]}
    number = max([m["id"] for m in every()] + [0]) + 1
    folder = STAGE / str(number)
    for rel, code in files.items():
        target = folder / "files" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code)
    save(folder, {"id": number, "what": request[:200], "files": sorted(files), "state": "developed",
                  "approvals": 0, "at": time.strftime("%Y-%m-%d %H:%M")})
    return "তৈরি হলো #%d: %s\nএখন: /evolve review %d" % (number, ", ".join(sorted(files)), number)


def review(number):
    folder, meta = load(number)
    out = []
    for rel in meta["files"]:
        new = (folder / "files" / rel).read_text()
        old = (TOP / rel).read_text() if (TOP / rel).exists() else ""
        out += list(difflib.unified_diff(old.splitlines(), new.splitlines(), "old/" + rel, "new/" + rel, lineterm=""))
        verdict, findings = codescan.scan(new)[:2]
        out.append("safety scan %s: %s %s" % (rel, verdict, str(findings)[:500]))
    meta.update(state="reviewed", seen=fingerprint(folder, meta), approvals=0)
    save(folder, meta)
    text = "\n".join(out)
    (folder / "diff.txt").write_text(text)
    if len(text) > 3000:
        text = text[:3000] + "\n... পুরো diff: %s" % (folder / "diff.txt")
    return text + "\n\nকোড দেখে ঠিক মনে হলে: /evolve test %s (টেস্টে এই কোড ফোনে চলবে)" % number


def run_tests(top, extra=()):
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, HOME=home, AVA_HOME=os.path.join(home, ".ava"), PYTHONPATH=str(top))
        for args in [["-c", "import ava.core.agent, ava.telegram_bot, ava.runall" + "".join(", " + m for m in extra)],
                     ["-m", "unittest", "discover", "-s", "tests"]][:2 if (Path(top) / "tests").is_dir() else 1]:
            done = subprocess.run([sys.executable] + args, cwd=str(top), env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
            if done.returncode:
                return False, done.stdout.decode("utf-8", "replace")[-1500:]
    return True, "OK"


def test(number):
    folder, meta = load(number)
    if meta.get("seen") != fingerprint(folder, meta):
        return "আগে /evolve review %s দিন।" % number
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp)
        for name in ("ava", "tests"):
            if (TOP / name).exists():
                shutil.copytree(str(TOP / name), str(copy / name), ignore=shutil.ignore_patterns("__pycache__", "*.bak*"))
        if (TOP / "pyproject.toml").exists():
            shutil.copy(str(TOP / "pyproject.toml"), str(copy))
        for rel in meta["files"]:
            (copy / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(str(folder / "files" / rel), str(copy / rel))
        good, output = run_tests(copy, [rel[:-3].replace("/", ".") for rel in meta["files"]])
    meta.update(state="tested" if good else "failed", approvals=0)
    save(folder, meta)
    return ("টেস্ট পাস। /evolve approve %s তিনবার দিলে বসবে।" % number if good else "টেস্ট ফেল:\n" + output)


def undo(folder, meta):
    for rel in meta["files"]:
        saved = folder / "original" / rel
        if saved.exists():
            shutil.copy(str(saved), str(TOP / rel))
        elif (TOP / rel).exists():
            (TOP / rel).unlink()


def approve(number):
    folder, meta = load(number)
    if meta["state"] != "tested" or meta.get("seen") != fingerprint(folder, meta):
        return "বসানোর আগে review আর test লাগবে (কোড বদলালে আবার)।"
    meta["approvals"] += 1
    if meta["approvals"] < 3:
        save(folder, meta)
        return "অনুমতি %d/3। আবার দিন: /evolve approve %s" % (meta["approvals"], number)
    for rel in meta["files"]:
        if (TOP / rel).exists():
            (folder / "original" / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(str(TOP / rel), str(folder / "original" / rel))
        (TOP / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(str(folder / "files" / rel), str(TOP / rel))
        aiedits.note(str(TOP / rel))
    good, output = run_tests(TOP, [rel[:-3].replace("/", ".") for rel in meta["files"]])
    if not good:
        undo(folder, meta)
    meta.update(state="deployed" if good else "failed", approvals=0)
    save(folder, meta)
    return ("বসানো হলো #%s। ava-run বন্ধ করে আবার চালান। ফেরাতে: /evolve rollback %s" % (number, number)
            if good else "বসানোর পর টেস্ট ফেল, আগের কোড ফিরিয়ে দিলাম:\n" + output)


def reject(number):
    folder, meta = load(number)
    if meta["state"] == "deployed":
        return "এটা বসানো আছে; /evolve rollback ব্যবহার করুন।"
    meta.update(state="rejected", approvals=0)
    save(folder, meta)
    return "বাতিল করলাম।"


def rollback(number):
    folder, meta = load(number)
    if meta["state"] != "deployed":
        return "এটা বসানো নেই।"
    later = [m["id"] for m in every() if m["state"] == "deployed" and m["id"] > meta["id"]
             and set(m["files"]) & set(meta["files"])]
    if later:
        return "আগে পরের পরিবর্তন ফেরান: %s" % later
    undo(folder, meta)
    meta["state"] = "rolled back"
    save(folder, meta)
    return "ফিরিয়ে দিলাম। ava-run আবার চালান।"


def rows(states=None):
    found = ["#%d %s | %s | %s" % (m["id"], m["state"], m["at"], m["what"][:60]) for m in every()
             if not states or m["state"] in states]
    return "\n".join(found) or "কিছু নেই।"


def health():
    good, output = run_tests(TOP)
    return "সব টেস্ট পাস।" if good else "সমস্যা:\n" + output


HELP = ("/evolve develop কী চান\n/evolve review N\n/evolve test N\n/evolve approve N (৩ বার)\n"
        "/evolve reject N\n/evolve rollback N\n/evolve status | pending | history | health")


def command(words):
    name, rest = (words[0].lower(), words[1:]) if words else ("help", [])
    try:
        if name == "develop" and rest:
            return develop(" ".join(rest))
        if name in ("review", "test", "approve", "reject", "rollback") and rest:
            return {"review": review, "test": test, "approve": approve, "reject": reject,
                    "rollback": rollback}[name](rest[0].lstrip("#"))
        if name in ("status", "history"):
            return rows()
        if name == "pending":
            return rows(("developed", "reviewed", "tested"))
        if name == "health":
            return health()
    except Exception as error:
        return "হলো না: %s" % str(error)[:500]
    return HELP


if __name__ == "__main__":
    print(command(sys.argv[1:]))
