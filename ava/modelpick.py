"""Every model of every provider: pages, search, and switching the model later."""
import getpass

from . import catalog, config, localmodels, provider_cmd as pc, wizard
from .providers import compat
from .providers import openrouter as orr

PAGE = 20


def all_models(key, secret, base):
    """The provider's full list; on OpenRouter the free ones come first."""
    if key == "openrouter":
        if secret:
            orr.check_key(secret)
        rows = compat.list_models(base, secret)
        return sorted(rows, key=lambda m: (not (m.endswith(":free") or m == "openrouter/free"), m))
    try:
        rows = compat.list_models(base, secret)
    except compat.ApiError as e:
        if e.status in (0, 401, 403):
            raise
        return []
    if key == "codex":
        rows = sorted(rows, key=lambda m: ("codex" not in m, m))
    return rows


def choose(models, default):
    """Number picks, n/p turns the page, any word searches, Enter keeps the default."""
    word, page = "", 0
    while True:
        rows = [m for m in models if word in m.lower()]
        pages = max(1, (len(rows) + PAGE - 1) // PAGE)
        page = max(0, min(page, pages - 1))
        localmodels.clear()
        for i in range(page * PAGE, min(len(rows), (page + 1) * PAGE)):
            print("%3d) %s" % (i + 1, rows[i]))
        print(wizard.t("মোট %d টি মডেল, পাতা %d/%d" % (len(rows), page + 1, pages),
                       "%d models, page %d/%d" % (len(rows), page + 1, pages)))
        print(wizard.t("নম্বর=বাছাই n=পরের p=আগের all=সব\nনাম লিখলে খুঁজবে | Enter = %s" % (default or "বাদ"),
                       "number=pick n=next p=back all=reset\ntype to search | Enter = %s" % (default or "skip")))
        pick = input("> ").strip()
        if not pick:
            return default
        low = pick.lower()
        if low == "n":
            page += 1
        elif low == "p":
            page -= 1
        elif low == "all":
            word, page = "", 0
        elif pick.isdigit():
            if 1 <= int(pick) <= len(rows):
                return rows[int(pick) - 1]
        elif pick in models or ("/" in pick and not any(low in m.lower() for m in models)):
            return pick
        else:
            word, page = low, 0
            if not any(word in m.lower() for m in models):
                if wizard.yes("তালিকায় নেই। '%s' নামটাই ব্যবহার করব?" % pick,
                              "Not in the list. Use the name '%s' anyway?" % pick):
                    return pick
                word = ""


def first(name):
    """The chosen provider is tried before the others."""
    cfg = pc._load_migrated()
    cfg["providers"].sort(key=lambda p: p.get("name") != name)
    config.save(cfg)


def add_provider(key):
    _, title, base, default, where = catalog.info(key)
    print("\n%s\n%s https://%s" % (title, wizard.t("কী নিন:", "Get a key:"), where))
    secret = getpass.getpass(wizard.t("API কী পেস্ট করুন (দেখা যাবে না), Enter = বাদ: ",
                                      "Paste the API key (hidden), Enter = skip: ")).strip().strip("\"'")
    if not secret:
        return None
    try:
        models = all_models(key, secret, base)
    except (compat.ApiError, orr.ProviderError) as e:
        print(wizard.t("হলো না: ", "Failed: ") + str(e).replace(secret, "***")[:200])
        return None
    if models and default not in models:
        default = pc._auto_model(key, models)
    model = choose(models, default)
    if not model:
        return None
    name = pc.commit(key, secret, base, model)
    first(name)
    print(wizard.t("যুক্ত হলো: ", "Added: ") + "%s (%s)" % (name, model))
    return name


def change():
    """Pick another model for a provider that is already saved."""
    rows = pc._load_migrated().get("providers", [])
    print("\n 0) " + wizard.t("সব AI-এর সব মডেলের তালিকা দেখুন", "Browse all models of all AI companies"))
    for i, p in enumerate(rows, 1):
        print("%2d) %s (%s)" % (i, p["name"], p["model"]))
    pick = wizard.ask("নম্বর (Enter = বের হন)", "Number (Enter = exit)")
    if pick == "0":
        chosen = choose(all_models("openrouter", "", "https://openrouter.ai/api/v1"), "")
        if chosen:
            print(wizard.t("এই মডেল OpenRouter কী দিয়ে ব্যবহার করা যায়: ",
                           "You can use this model with an OpenRouter key: ") + chosen)
        return
    if not (pick.isdigit() and 1 <= int(pick) <= len(rows)):
        return
    p = rows[int(pick) - 1]
    models = all_models(p.get("type", "custom"), p["api_key"], p["base_url"])
    model = choose(models, p["model"])
    cfg = pc._load_migrated()
    for row in cfg["providers"]:
        if row.get("name") == p["name"]:
            row["model"] = model
    config.save(cfg)
    first(p["name"])
    print(wizard.t("এখন ব্যবহার হবে: ", "Now using: ") + "%s (%s)" % (p["name"], model))


def main():
    wizard._lang[0] = "en"
    try:
        change()
    except (KeyboardInterrupt, EOFError):
        print()
    except (compat.ApiError, orr.ProviderError) as e:
        print(str(e)[:200])
    return 0


if __name__ == "__main__":
    main()
