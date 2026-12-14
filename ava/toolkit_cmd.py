"""ava-skills tool-check | tool-doc | tool-versions | tool-rollback | tool-log
(Phase 3). Logic lives in ava.core.toolkit; nothing here runs tool code."""
import os
import sys
import time

from .core import toolkit

USAGE = (
    "ava-skills tool-check <file.py>       validate a tool file (no code is run) + duplicate check\n"
    "ava-skills tool-doc <name>            documentation of one of your tools\n"
    "ava-skills tool-versions <name>       saved older versions of a tool\n"
    "ava-skills tool-rollback <name> [id]  restore an older version (undoable)\n"
    "ava-skills tool-log [count]           recent tool runs"
)


def main(a):
    cmd = a[0] if a else ""
    if cmd == "tool-check" and len(a) == 2:
        if not os.path.isfile(a[1]):
            print("ERROR: no such file: " + a[1])
            return 1
        with open(a[1]) as f:
            res = toolkit.validate(f.read())
        print("tool    : %s" % (res["name"] or "?"))
        print("verdict : %s" % res["verdict"])
        for p in res["problems"]:
            print("  PROBLEM : " + p)
        for w in res["warnings"]:
            print("  note    : " + w)
        for other, why in toolkit.duplicates(res["name"], res["description"]):
            print("  similar : %s (%s)" % (other, why))
        return 1 if res["verdict"] == "block" else 0
    if cmd == "tool-doc" and len(a) == 2:
        text = toolkit.doc_of(a[1])
        print(text if text else "ERROR: no such user tool")
        return 0 if text else 1
    if cmd == "tool-versions" and len(a) == 2:
        rows = toolkit.versions(a[1])
        if not rows:
            print("(no saved versions yet)")
        for r in rows:
            print("%4d  %s  %d bytes" % (r["id"], time.strftime(
                "%Y-%m-%d %H:%M", time.localtime(r["time"])), r["size"]))
        return 0
    if cmd == "tool-rollback" and len(a) in (2, 3):
        ok, msg = toolkit.rollback(a[1], a[2] if len(a) == 3 else None)
        print(msg if ok else "ERROR: " + msg)
        return 0 if ok else 1
    if cmd == "tool-log":
        n = int(a[1]) if len(a) > 1 and a[1].isdigit() else 20
        rows = toolkit.recent_runs(n)
        if not rows:
            print("(no recorded tool runs yet)")
        for r in rows:
            print("%s %-12s %s %.2fs %s" % (r["t"], r["tool"], "ok " if r["ok"]
                                            else "ERR", r["sec"], r["result"][:60]))
        return 0
    print(USAGE)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
