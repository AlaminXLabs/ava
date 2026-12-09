import getpass

from . import config
from .providers import compat, pool
from .providers import openrouter as orr

TAGS = ("code", "reasoning", "chat")
USAGE = ("ava provider add | list | test [name] | model <name> <model> | "
         "tag <name> code,reasoning,chat|none | enable|disable|remove <name>")


def _mask(s):
    return (s[:6] + "..." + s[-4:]) if len(s) > 12 else "set"


def _scrub(text, key):
    return text.replace(key, "***") if key else text


def _auto_tags(model):
    m = model.lower()
    if any(w in m for w in ("coder", "codestral", "-code")):
        return ["code"]
    if any(w in m for w in ("reason", "r1", "think")):
        return ["reasoning"]
    return []


def prepare(ptype, key, base):
    try:
        if ptype == "openrouter":
            orr.check_key(key)
            return orr.free_models()
        return compat.list_models(base, key)
    except compat.ApiError as e:
        if e.status in (401, 403) or e.status == 0:
            raise ValueError("key rejected or network error: " + _scrub(str(e), key)[:120])
        return []
    except orr.ProviderError as e:
        raise ValueError("key rejected or network error: " + _scrub(str(e), key)[:120])


def _auto_model(ptype, models):
    if not models:
        return ""
    if ptype == "openrouter" and "openrouter/free" in models:
        return "openrouter/free"
    for hint in pool.PRESETS.get(ptype, ("", ()))[1]:
        for m in models:
            if hint in m.lower():
                return m
    return models[0]


def commit(ptype, key, base, model):
    cfg = config.load()
    plist = cfg.get("providers", [])
    used = {p.get("name") for p in plist} | {"openrouter-main"}
    name, i = ptype, 2
    while name in used:
        name = "%s%d" % (ptype, i)
        i += 1
    plist.append({
        "name": name, "type": ptype,
        "base_url": base or pool.PRESETS[ptype][0],
        "api_key": key, "model": model, "enabled": True,
        "tags": _auto_tags(model),
    })
    cfg["providers"] = plist
    config.save(cfg)
    return name


def addkey_from_text(text):
    parts = text.split()
    names = ", ".join(pool.PRESETS)
    if len(parts) < 3 or parts[1].lower() not in pool.PRESETS:
        return ("Usage: /addkey <provider> <api_key> [model]\nProviders: %s\n"
                "custom: /addkey custom <key> <model> <base_url>" % names)
    ptype, key = parts[1].lower(), parts[2]
    model = parts[3] if len(parts) > 3 else ""
    base = pool.PRESETS[ptype][0]
    if ptype == "custom":
        if len(parts) < 5 or not parts[4].startswith("http"):
            return "custom needs: /addkey custom <key> <model> <base_url>"
        base = parts[4]
    try:
        models = prepare(ptype, key, base)
    except ValueError as e:
        return "Failed: %s" % _scrub(str(e), key)
    if not model:
        model = _auto_model(ptype, models)
    if not model:
        return "Key works but no model could be chosen. Add the model name at the end."
    name = commit(ptype, key, base, model)
    return ("Added '%s' with model %s. This key was not sent to the AI or saved in "
            "chat history. Delete your message if it is still visible." % (name, model))


def _load_migrated():
    cfg = config.load()
    plist = cfg.get("providers", [])
    o = cfg["openrouter"]
    if o["api_key"] and o["model"] and not any(p.get("api_key") == o["api_key"] for p in plist):
        plist.insert(0, {
            "name": "openrouter-main", "type": "openrouter",
            "base_url": pool.PRESETS["openrouter"][0], "api_key": o["api_key"],
            "model": o["model"], "enabled": True, "tags": _auto_tags(o["model"]),
        })
        cfg["providers"] = plist
        config.save(cfg)
    return cfg


def _cmd_add():
    names = list(pool.PRESETS)
    print("Providers:")
    for i, n in enumerate(names, 1):
        print("%2d) %s" % (i, n))
    pick = input("Type a number: ").strip()
    if not (pick.isdigit() and 1 <= int(pick) <= len(names)):
        print("Invalid number.")
        return 1
    ptype = names[int(pick) - 1]
    base = pool.PRESETS[ptype][0]
    if ptype == "custom":
        base = input("Base URL (OpenAI-compatible, like https://host/v1): ").strip()
        if not base.startswith("http"):
            print("Invalid URL.")
            return 1
    key = getpass.getpass("API key (hidden, paste then press Enter): ").strip().strip("\"'")
    if not key:
        print("Nothing pasted.")
        return 1
    try:
        models = prepare(ptype, key, base)
    except ValueError as e:
        print("Failed:", e)
        return 1
    print("Key OK. Models found:", len(models))
    if models:
        show = models[:30]
        for i, m in enumerate(show, 1):
            print("%2d) %s" % (i, m))
        print("Enter = automatic, number = pick, or type a model name")
        ans = input("Model: ").strip()
        if ans.isdigit() and 1 <= int(ans) <= len(show):
            model = show[int(ans) - 1]
        elif ans:
            model = ans
        else:
            model = _auto_model(ptype, models)
    else:
        model = input("Model name: ").strip()
    if not model:
        print("No model chosen.")
        return 1
    name = commit(ptype, key, base, model)
    print("Added '%s' with model %s" % (name, model))
    return 0


def _cmd_list():
    plist = pool.providers(config.load())
    if not plist:
        print("No providers yet. Run: ava provider add")
        return 0
    print("Order = tried first to last (matching tags go first per task):")
    for i, p in enumerate(plist, 1):
        print("%d) %s [%s] %s%s key=%s tags=%s" % (
            i, p["name"], p.get("type", "?"), p["model"],
            "" if p.get("enabled", True) else " (disabled)",
            _mask(p["api_key"]), ",".join(p.get("tags", [])) or "-"))
    return 0


def _find(cfg, name):
    for p in cfg.get("providers", []):
        if p.get("name") == name:
            return p
    return None


def _cmd_edit(action, name):
    cfg = _load_migrated()
    p = _find(cfg, name)
    if p is None:
        print("No provider named", name)
        return 1
    if action == "remove":
        cfg["providers"].remove(p)
        if p.get("api_key") == cfg["openrouter"]["api_key"]:
            cfg["openrouter"]["api_key"] = ""
            cfg["openrouter"]["model"] = ""
    else:
        p["enabled"] = action == "enable"
    config.save(cfg)
    print("%s: %s" % (action, name))
    return 0


def _cmd_model(name, model):
    cfg = _load_migrated()
    p = _find(cfg, name)
    if p is None:
        print("No provider named", name)
        return 1
    p["model"] = model
    config.save(cfg)
    print("%s now uses %s" % (name, model))
    return 0


def _cmd_tag(name, tags):
    want = [] if tags == "none" else [t for t in tags.split(",") if t]
    if any(t not in TAGS for t in want):
        print("Tags must be from:", ", ".join(TAGS), "or none")
        return 1
    cfg = _load_migrated()
    p = _find(cfg, name)
    if p is None:
        print("No provider named", name)
        return 1
    p["tags"] = want
    config.save(cfg)
    print("%s tags: %s" % (name, ",".join(want) or "-"))
    return 0


def _cmd_test(only):
    plist = [p for p in pool.providers(config.load()) if not only or p["name"] == only]
    if not plist:
        print("No matching provider.")
        return 1
    ask = [{"role": "user", "content": "Reply with the single word OK"}]
    for p in plist:
        try:
            r = compat.chat(p["base_url"], p["api_key"], p["model"], ask, timeout=60)
            print("OK   %s (%s): %s" % (p["name"], p["model"], r.strip()[:30] or "(empty)"))
        except compat.ApiError as e:
            print("FAIL %s (%s): %s" % (p["name"], p["model"], _scrub(str(e), p["api_key"])[:140]))
    return 0


def cmd_provider(args):
    sub = args[0] if args else "list"
    rest = args[1:]
    if sub == "add":
        return _cmd_add()
    if sub == "list":
        return _cmd_list()
    if sub in ("remove", "enable", "disable") and rest:
        return _cmd_edit(sub, rest[0])
    if sub == "model" and len(rest) >= 2:
        return _cmd_model(rest[0], rest[1])
    if sub == "tag" and len(rest) >= 2:
        return _cmd_tag(rest[0], rest[1])
    if sub == "test":
        return _cmd_test(rest[0] if rest else "")
    print("Use:", USAGE)
    return 1
