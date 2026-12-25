"""Permission grants per messaging platform.

You choose once, when you add a platform, how much AVA may do by itself
when you talk to it there. Blocked patterns (like deleting your home
folder) stay blocked at every level.
"""
import sys
import time

from . import config

LEVELS = ("ask", "normal", "full")
INFO = {
    "ask": "ask me before every action (safest)",
    "normal": "work by itself; ask only for dangerous commands",
    "full": "do everything by itself, even dangerous commands",
}
CONFIRM = {"normal": "OK", "full": "FULL"}
LOG = config.HOME / "grants.log"


def get(platform):
    g = (config.load().get("grants") or {}).get(platform) or {}
    level = g.get("level", "ask")
    return level if level in LEVELS else "ask"


def set_level(platform, level):
    cfg = config.load()
    d = dict(cfg.get("grants") or {})
    d[platform] = {"level": level, "time": time.strftime("%Y-%m-%d %H:%M")}
    cfg["grants"] = d
    config.save(cfg)


def allows(platform, level):
    g = get(platform)
    if g == "full":
        return level in ("ask", "danger")
    if g == "normal":
        return level == "ask"
    return False


def _log(platform, tool, summary, level):
    try:
        config.HOME.mkdir(parents=True, exist_ok=True)
        with open(str(LOG), "a") as f:
            f.write("%s %s [%s] %s: %s\n" % (
                time.strftime("%Y-%m-%d %H:%M:%S"), platform, level,
                tool, summary[:200].replace("\n", " ")))
    except OSError:
        pass


def wrap(platform, approver):
    """Auto-approve what the grant covers; otherwise ask as before."""
    def inner(tool, summary, level, reason):
        if allows(platform, level):
            _log(platform, tool, summary, level)
            return True
        return approver(tool, summary, level, reason)
    return inner


def setup_prompt(platform):
    print("\nWhat may AVA do by itself when you talk to it on %s?" % platform)
    print("  1) %s" % INFO["ask"])
    print("  2) %s" % INFO["normal"])
    print("  3) %s" % INFO["full"])
    print("Blocked forever at every level: wiping your home folder, mkfs,")
    print("writing to disk devices and similar.")
    try:
        pick = input("Choose 1, 2 or 3 [1]: ").strip() or "1"
    except EOFError:
        pick = "1"
    level = {"1": "ask", "2": "normal", "3": "full"}.get(pick, "ask")
    if level != "ask":
        word = CONFIRM[level]
        try:
            ok = input("Type %s to confirm: " % word).strip() == word
        except EOFError:
            ok = False
        if not ok:
            level = "ask"
            print("Not confirmed. Kept: ask every time.")
    set_level(platform, level)
    print("%s permission: %s" % (platform, level))
    return level


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else "list"
    if cmd == "list":
        g = (config.load().get("grants") or {})
        names = sorted(set(["telegram", "discord"]) | set(g))
        for n in names:
            print("%-10s %-7s %s" % (n, get(n), INFO[get(n)]))
        return 0
    if cmd == "set" and len(a) == 3 and a[2] in LEVELS:
        if a[2] != "ask":
            word = CONFIRM[a[2]]
            if input("Type %s to confirm: " % word).strip() != word:
                print("Not confirmed.")
                return 1
        set_level(a[1], a[2])
        print("%s permission: %s" % (a[1], a[2]))
        return 0
    if cmd == "revoke" and len(a) == 2:
        set_level(a[1], "ask")
        print("%s permission: ask" % a[1])
        return 0
    if cmd == "log":
        print(LOG.read_text()[-3000:] if LOG.exists() else "(nothing yet)")
        return 0
    print("usage: grants [list | set <platform> ask|normal|full | "
          "revoke <platform> | log]")
    return 1


if __name__ == "__main__":
    sys.exit(main())


# SOURCE_ALWAYS_ASKS: no standing permission covers code changes
_plain_wrap = wrap


def wrap(platform, approver):
    plain = _plain_wrap(platform, approver)

    def inner(tool, summary, level, reason):
        if summary.startswith("AVA SOURCE"):
            return approver(tool, summary, level, reason)
        return plain(tool, summary, level, reason)
    return inner
