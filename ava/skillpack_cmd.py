"""ava-skills pack | inspect-pack | install-pack  (Phase 2, step 4).

New subcommands only; the old `ava-skills export` (snapshot of all skills)
is unchanged. Logic lives in ava.core.skillpack.
"""
import os
import sys

from .core import skillpack

USAGE = (
    "ava-skills pack <name> [folder]      export one skill as <name>.zip (Agent Skills layout)\n"
    "ava-skills inspect-pack <file.zip>   safety + compatibility report, installs nothing\n"
    "ava-skills install-pack <file.zip>   show the report, then ask before installing"
)


def _print_report(rep):
    print("skill   : %s" % (rep["name"] or "?"))
    print("verdict : %s" % rep["verdict"])
    for p in rep["problems"]:
        print("  PROBLEM : " + p)
    for w in rep["warnings"]:
        print("  warning : " + w)
    print("files   : %d" % len(rep["files"]))


def _inspect(path):
    try:
        return skillpack.inspect(path)
    except (OSError, ValueError) as e:
        print("ERROR: cannot read pack: %s" % e)
    except Exception as e:  # bad zip files raise zipfile.BadZipFile
        print("ERROR: not a valid zip: %s" % e)
    return None


def main(a):
    cmd = a[0] if a else ""
    if cmd == "pack" and len(a) >= 2:
        dest = a[2] if len(a) > 2 else os.path.expanduser("~")
        try:
            print("saved:", skillpack.export_skill(a[1], dest))
            return 0
        except ValueError as e:
            print("ERROR: %s" % e)
            return 1
    if cmd == "inspect-pack" and len(a) == 2:
        rep = _inspect(a[1])
        if rep is None:
            return 1
        _print_report(rep)
        return 1 if rep["verdict"] == "block" else 0
    if cmd == "install-pack" and len(a) == 2:
        rep = _inspect(a[1])
        if rep is None:
            return 1
        _print_report(rep)
        if rep["verdict"] == "block":
            print("not installed: fix the problems above")
            return 1
        if not sys.stdin.isatty():
            print("not installed: needs an interactive terminal to confirm")
            return 1
        if input("Install this skill? [y/N] ").strip().lower() != "y":
            print("cancelled")
            return 1
        ok, msg = skillpack.install(a[1], confirmed=True)
        print(msg if ok else "ERROR: " + msg)
        return 0 if ok else 1
    print(USAGE)
    return 1
