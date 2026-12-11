"""ava-service: connect any web service with its token (hidden input).

The agent can then use the `api` tool on it and do whatever the token's
own permissions allow. The token is stored in ~/.ava/config.json (600).
"""
import getpass
import re
import sys
from urllib.parse import urlparse

from . import config

BUILTIN = ("github", "discord", "telegram")
AUTHS = ("Bearer", "Bot", "raw")


def _list():
    cfg = config.load()
    print("built in : github, discord, telegram (from their own setup)")
    sv = cfg.get("services") or {}
    for n in sorted(sv):
        v = sv[n]
        print("%-10s %s  auth=%s header=%s" % (
            n, v.get("base"), v.get("auth", "Bearer"),
            v.get("header", "Authorization")))
    if not sv:
        print("no extra services yet. Add: ava-service add NAME BASE_URL")
    return 0


def _add(a):
    if len(a) < 2:
        print("usage: ava-service add NAME BASE_URL [Bearer|Bot|raw] "
              "[HEADER]")
        return 1
    name, base = a[0].lower(), a[1].rstrip("/")
    auth = a[2] if len(a) > 2 else "Bearer"
    header = a[3] if len(a) > 3 else "Authorization"
    if not re.match(r"^[a-z][a-z0-9_-]{1,30}$", name) or name in BUILTIN:
        print("bad name (letters, digits, - _; not github/discord/telegram)")
        return 1
    u = urlparse(base)
    if u.scheme != "https" or not u.hostname:
        print("base URL must start with https://")
        return 1
    if auth not in AUTHS:
        print("auth must be one of: " + ", ".join(AUTHS))
        return 1
    print("The agent can do whatever this token's permissions allow.")
    print("Create the token with only the permissions you want.")
    token = getpass.getpass("Token (hidden): ").strip()
    if not token:
        print("No token. Stopped.")
        return 1
    cfg = config.load()
    sv = dict(cfg.get("services") or {})
    sv[name] = {"base": base, "token": token, "auth": auth,
                "header": header}
    cfg["services"] = sv
    config.save(cfg)
    print("Saved %s -> %s" % (name, base))
    return 0


def _remove(a):
    cfg = config.load()
    sv = dict(cfg.get("services") or {})
    if len(a) != 1 or a[0] not in sv:
        print("usage: ava-service remove NAME")
        return 1
    del sv[a[0]]
    cfg["services"] = sv
    config.save(cfg)
    print("Removed " + a[0])
    return 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else "list"
    if cmd == "list":
        return _list()
    if cmd == "add":
        return _add(a[1:])
    if cmd == "remove":
        return _remove(a[1:])
    print("usage: ava-service list | add NAME BASE_URL [AUTH] [HEADER] "
          "| remove NAME")
    return 1


if __name__ == "__main__":
    sys.exit(main())
