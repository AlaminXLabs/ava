"""ava gateway: run every enabled messaging platform with one shared brain.

  python -m ava.gateway list                  adapters, owners, permission level
  python -m ava.gateway owner <name> <id>     allow this id to command AVA there
  python -m ava.gateway enable|disable <name>
  python -m ava.gateway set <name> <key> <value>   e.g. set webhook token <secret>
  python -m ava.gateway run [name ...]        no names = all enabled

Telegram, Discord and WhatsApp keep their own commands (ava telegram run, ...);
this gateway is for every other platform, present and future. How much AVA may
do by itself on a platform is set with:  ava grants set <name> ask|normal|full
"""
import sys
import threading

from . import channels, config, grants
from .core.channel import Gateway

USAGE = __doc__


def _section(cfg, name):
    return dict((cfg.get("channels") or {}).get(name) or {})


def _store(name, mutate):
    cfg = config.load()
    chans = dict(cfg.get("channels") or {})
    sec = dict(chans.get(name) or {})
    mutate(sec)
    chans[name] = sec
    cfg["channels"] = chans
    config.save(cfg)
    return sec


def cmd_list():
    found, errors = channels.available()
    cfg = config.load()
    print("%-10s %-8s %-7s %-6s %s" % ("PLATFORM", "STATE", "OWNERS", "LEVEL", "ABOUT"))
    for name in sorted(found):
        sec = _section(cfg, name)
        print("%-10s %-8s %-7d %-6s %s" % (
            name, "on" if sec.get("enabled") else "off",
            len(sec.get("owner_ids") or []), grants.get(name),
            getattr(found[name], "DESCRIPTION", "")))
    for name, why in sorted(errors.items()):
        print("%-10s BROKEN: %s" % (name, why))
    print("(Telegram, Discord, WhatsApp: ava telegram run | ava-discord run | python -m ava.whatsapp_bot run)")
    return 0


def cmd_run(names, stop=None):
    found, errors = channels.available()
    cfg = config.load()
    if not names:
        names = [n for n in sorted(found) if _section(cfg, n).get("enabled")]
    if not names:
        print("Nothing enabled. Try: python -m ava.gateway enable <name>")
        return 1
    stop = stop or threading.Event()
    threads = []
    for name in names:
        if name not in found:
            print("%s: not available%s" % (name, (" (%s)" % errors[name]) if name in errors else ""))
            continue
        sec = _section(cfg, name)
        owners = [str(o) for o in sec.get("owner_ids") or []]
        if not owners:
            print("%s: skipped, no owner yet. Run: python -m ava.gateway owner %s <id>" % (name, name))
            continue
        try:
            ch = found[name].create(sec)
        except Exception as e:
            print("%s: cannot start: %s" % (name, e))
            continue
        gw = Gateway(ch, owners, public=bool(sec.get("public")))
        t = threading.Thread(target=gw.run, args=(stop.is_set,), daemon=True)
        t.start()
        threads.append(t)
        print("%s running. owners: %d, permission: %s" % (name, len(owners), grants.get(name)))
    if not threads:
        return 1
    try:
        while any(t.is_alive() for t in threads) and not stop.is_set():
            stop.wait(1)
    except KeyboardInterrupt:
        print("\nStopping...")
    stop.set()
    return 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else ""
    if cmd == "list":
        return cmd_list()
    if cmd == "run":
        return cmd_run(a[1:])
    if cmd in ("enable", "disable") and len(a) == 2:
        found, _ = channels.available()
        if a[1] not in found:
            print("ERROR: unknown platform '%s' (see: list)" % a[1])
            return 1
        _store(a[1], lambda s: s.update(enabled=(cmd == "enable")))
        print("%s: %s" % (a[1], "on" if cmd == "enable" else "off"))
        return 0
    if cmd == "set" and len(a) == 4:
        found, _ = channels.available()
        if a[1] not in found:
            print("ERROR: unknown platform '%s' (see: list)" % a[1])
            return 1
        if a[2] in ("owner_ids", "enabled"):
            print("ERROR: use the owner / enable commands for that")
            return 1
        val = a[3]
        if val.isdigit():
            val = int(val)
        elif val.lower() in ("true", "false"):
            val = val.lower() == "true"
        _store(a[1], lambda sec: sec.__setitem__(a[2], val))
        print("%s: %s saved" % (a[1], a[2]))
        return 0
    if cmd == "owner" and len(a) == 3:
        found, _ = channels.available()
        if a[1] not in found:
            print("ERROR: unknown platform '%s' (see: list)" % a[1])
            return 1

        def add(sec):
            ids = [str(i) for i in sec.get("owner_ids") or []]
            if a[2] not in ids:
                ids.append(a[2])
            sec["owner_ids"] = ids
        _store(a[1], add)
        print("%s: %s may now command AVA" % (a[1], a[2]))
        return 0
    print(USAGE)
    return 1


if __name__ == "__main__":
    sys.exit(main())
