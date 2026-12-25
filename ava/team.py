"""Main agent plans, workers do, supervisors check, a committee investigates mistakes."""
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import config, memorydb, tools
from .cronlib import HOME
from .providers import pool
from .tools import skills, subagent

MAX_TASKS = 20
STOP = threading.Event()
BUSY = threading.Lock()
STATUS = {}


def ask(prompt):
    return str(pool.make_chat_fn()([{"role": "user", "content": prompt}]))


def free_mb():
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 600


def parallel():
    """How many agents run at once, from the memory that is free now."""
    return max(1, min(6, free_mb() // 250))


def plan(goal):
    lessons = "\n".join(t[:300] for _, _, t in memorydb.recall("lesson " + goal, "owner", 3, False)
                        if t.startswith("lesson"))
    reply = ask("You are the main agent. Split the job into independent research or writing "
                "parts, only as many as it needs (1 to %d). Each part names its specialist, "
                "like 'Android specialist: ...'. Reply with only a JSON list of strings.\n"
                "Past lessons:\n%s\nJOB: %s" % (MAX_TASKS, lessons or "none", goal))
    found = re.search(r"\[.*\]", reply, re.S)
    try:
        parts = [str(p)[:600] for p in json.loads(found.group(0))]
    except (AttributeError, ValueError):
        parts = [goal]
    return parts[:MAX_TASKS] or [goal]


def review(goal, numbered, role):
    """numbered: [(n, task, report)] -> {n: reason} for the reports with a problem."""
    body = "\n\n".join("REPORT %d\nTASK: %s\n%s" % (n, t, r[:1500]) for n, t, r in numbered)
    reply = ask("You are an independent %s. You did not write these reports. For each one "
                "write one line: '<number>: OK' or '<number>: PROBLEM <short reason>'. Flag "
                "only real errors, missing parts or claims without support.\nJOB: %s\n\n%s"
                % (role, goal, body))
    return {int(n): why.strip()[:300] for n, why in
            re.findall(r"(?im)^\W*(?:report\s*)?(\d+)\W+PROBLEM\b[:\s-]*(.*)$", reply)}


def run(goal, post, deep=False):
    if not BUSY.acquire(False):
        return post("আরেকটা টিম কাজ করছে। থামাতে লিখুন: team stop")
    try:
        _run(goal, post, deep)
    except Exception as e:
        post("❌ টিমের কাজ থেমে গেছে: %s" % type(e).__name__)
    finally:
        STATUS["stage"] = "শেষ"
        BUSY.release()


def _run(goal, post, deep):
    STOP.clear()
    cfg, began = config.load()["openrouter"], time.time()
    STATUS.clear()
    STATUS.update(goal=goal[:200], stage="পরিকল্পনা", total=0, active=0, done=0, failed=0,
                  supervisors=0, problems=0)
    post.update(show())
    parts = plan(goal)
    STATUS.update(total=len(parts), stage="কাজ চলছে")
    post.update(show())
    lock = threading.Lock()

    def work(task):
        if STOP.is_set():
            return "বন্ধ করা হয়েছে"
        with lock:
            STATUS["active"] += 1
            post.update(show(task))
        report = subagent._work(task, cfg, None)
        bad = report.startswith(("Helper model failed", "No report"))
        with lock:
            STATUS["active"] -= 1
            STATUS["failed" if bad else "done"] += 1
            post.update(show())
        return report

    with ThreadPoolExecutor(max_workers=parallel()) as team:
        reports = list(team.map(work, parts))
    if STOP.is_set():
        return post("⏹️ টিম থামানো হয়েছে।")
    STATUS["stage"] = "পরীক্ষা"
    items = [(i + 1, t, r) for i, (t, r) in enumerate(zip(parts, reports))]
    size = 1 if deep else 5
    problems = {}
    for start in range(0, len(items), size):
        roles = ["fact reviewer", "critic"] if deep else ["supervisor"]
        for role in roles:
            STATUS["supervisors"] += 1
            post.update(show())
            problems.update(review(goal, items[start:start + size], role))
    STATUS["problems"] = len(problems)
    for n, why in list(problems.items())[:8]:
        if not 1 <= n <= len(parts) or STOP.is_set():
            continue
        STATUS["stage"] = "তদন্ত"
        post.update(show("রিপোর্ট %d: %s" % (n, why)))
        cause = ask("You are the investigation committee. TASK: %s\nREPORT: %s\nPROBLEM: %s\n"
                    "In 2 short Bengali lines: the cause, and how to fix it."
                    % (parts[n - 1], reports[n - 1][:2000], why))[:500]
        reports[n - 1] = subagent._work("%s\nFix this problem: %s\n%s"
                                        % (parts[n - 1], why, cause), cfg, None)
        still = review(goal, [(n, parts[n - 1], reports[n - 1])], "second reviewer")
        memorydb.log("work", "owner", "knowledge", "lesson: task '%s' had problem '%s'. %s "
                     "After fix: %s" % (parts[n - 1][:200], why, cause,
                                        "still wrong" if still else "passed"))
        post("🔎 তদন্ত (অংশ %d)\nসমস্যা: %s\n%s\nফল: %s" % (
            n, why, cause, "এখনো ঠিক হয়নি" if still else "ঠিক হয়েছে"))
    STATUS["stage"] = "চূড়ান্ত রিপোর্ট"
    post.update(show())
    final = ask("You are the main agent. Write the final answer in clean simple Bengali from "
                "the reports. Say what is uncertain. No markdown.\nJOB: %s\n\n%s" % (
                    goal, "\n\n".join(r[:max(400, 12000 // len(reports))] for r in reports)))
    memorydb.log("work", "owner", "knowledge", "team job: %s\nresult: %s" % (goal, final[:2000]))
    STATUS["stage"] = "শেষ"
    post.update(show())
    post("📋 ফলাফল (%d সেকেন্ড)\n\n%s" % (time.time() - began, final))


def show(current=""):
    s = STATUS
    if not s:
        return "এখনো কোনো টিম চালানো হয়নি।"
    waiting = s["total"] - s["done"] - s["failed"] - s["active"]
    return ("👥 %s\nধাপ: %s\nমোট কাজ: %d | চলছে: %d | বাকি: %d | শেষ: %d | ব্যর্থ: %d\n"
            "পরীক্ষক: %d | সমস্যা: %d%s" % (
                s["goal"], s["stage"], s["total"], s["active"], waiting, s["done"],
                s["failed"], s["supervisors"], s["problems"],
                "\n▶ " + current[:150] if current else ""))


def dashboard():
    def mb(path):
        return os.path.getsize(path) / 1e6 if os.path.isfile(path) else 0
    disk = os.statvfs(str(HOME))
    with open("/proc/meminfo") as f:
        total = int(f.readline().split()[1]) // 1024
    return ("📊 ড্যাশবোর্ড\nRAM খালি: %d / %d MB\nফোনে খালি: %.1f GB\nCPU কোর: %d\n"
            "একসাথে এজেন্ট: %d\nজ্ঞানভাণ্ডার: %.1f MB\nস্কিল: %d | টুল: %d\n\n%s" % (
                free_mb(), total, disk.f_bavail * disk.f_frsize / 1e9, os.cpu_count() or 1,
                parallel(), mb(str(HOME / "memory.db")), len(skills.names()),
                len(tools.REGISTRY), show()))
