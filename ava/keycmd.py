"""ava-keys: save API keys safely and add the free Groq / Cloudflare providers."""
import getpass
import sys

from . import config, envkeys
from .providers import compat, pool

SPECS = {
    "groq": {
        "env": ["GROQ_API_KEY"],
        "base": "https://api.groq.com/openai/v1",
        "model": "llama-3.1-8b-instant",
        "api_key": "env:GROQ_API_KEY",
    },
    "cloudflare": {
        "env": ["CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_KEY"],
        "base": "https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/ai/v1",
        "model": "@cf/meta/llama-3.1-8b-instruct",
        "api_key": "env:CLOUDFLARE_API_KEY",
    },
}
USAGE = ("ava-keys add groq|cloudflare [model] | test groq|cloudflare | models groq|cloudflare | "
         "list | remove <ENV_NAME>")


def _ask(name):
    if name == "CLOUDFLARE_ACCOUNT_ID":
        return input("Cloudflare Account ID: ").strip()
    return getpass.getpass("%s (hidden, paste then Enter): " % name).strip().strip("\"'")


def add(kind, model=None):
    spec = SPECS[kind]
    for name in spec["env"]:
        if name in envkeys.read():
            print("%s is already saved (use: ava-keys remove %s to replace)" % (name, name))
            continue
        val = _ask(name)
        if not val:
            print("Nothing entered. Stopped.")
            return 1
        envkeys.set_key(name, val)
    cfg = config.load()
    plist = [p for p in cfg.get("providers", []) if p.get("name") != kind]
    plist.append({"name": kind, "type": "custom", "base_url": spec["base"],
                  "api_key": spec["api_key"], "model": model or spec["model"],
                  "enabled": True, "tags": [], "strict": True, "free_only": True})
    cfg["providers"] = plist
    config.save(cfg)
    print("Added provider '%s' (model %s). Key stays in ~/.ava/env, not in config." % (kind, model or spec["model"]))
    print("Test it: ava-keys test %s" % kind)
    return 0


def _provider(kind):
    for p in pool.providers(config.load()):
        if p.get("name") == kind:
            return p
    return None


def test(kind):
    p = _provider(kind)
    if not p:
        print("Provider '%s' is not ready. Run: ava-keys add %s" % (kind, kind))
        return 1
    try:
        reply = compat.chat(p["base_url"], p["api_key"], p["model"],
                            [{"role": "user", "content": "Reply with the single word OK"}], timeout=60)
    except compat.ApiError as e:
        text = str(e).replace(p["api_key"], "***")
        switch = pool._strict_switch(e)
        print("FAILED: %s" % text[:300])
        print("Meaning:", "rate limit / quota / temporary server problem (AVA will switch)" if switch else "NOT a quota problem: check key, account id or model name")
        return 1
    print("CONNECTED. Model %s replied: %s" % (p["model"], reply.strip()[:80]))
    return 0


def models(kind):
    p = _provider(kind)
    if not p:
        print("Provider '%s' is not ready." % kind)
        return 1
    try:
        for m in compat.list_models(p["base_url"], p["api_key"])[:40]:
            print(m)
    except compat.ApiError as e:
        print("Could not list models:", str(e).replace(p["api_key"], "***")[:200])
        return 1
    return 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(a) in (2, 3) and a[0] == "add" and a[1] in SPECS:
            return add(a[1], a[2] if len(a) == 3 else None)
        if len(a) == 2 and a[0] == "test" and a[1] in SPECS:
            return test(a[1])
        if len(a) == 2 and a[0] == "models" and a[1] in SPECS:
            return models(a[1])
        if a[:1] == ["list"]:
            for k, v in sorted(envkeys.read().items()):
                print("%s = %s" % (k, (v[:4] + "..." + v[-3:]) if len(v) > 10 else "set"))
            for p in config.load().get("providers", []):
                print("provider: %s (%s) %s" % (p.get("name"), p.get("model"), "strict" if p.get("strict") else ""))
            return 0
        if len(a) == 2 and a[0] == "remove":
            print("removed" if envkeys.remove_key(a[1]) else "no such key")
            return 0
    except (ValueError, KeyboardInterrupt) as e:
        print("Stopped." if isinstance(e, KeyboardInterrupt) else "Error: %s" % e)
        return 1
    print(USAGE)
    return 1


if __name__ == "__main__":
    sys.exit(main())
