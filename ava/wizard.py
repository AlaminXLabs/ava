"""First-run setup in Bangla or English. Every step can be skipped with Enter."""
import getpass
import shutil
import subprocess

from . import catalog, config
from .cronlib import HOME

DONE = HOME / "setup_done"
_lang = ["bn"]


def t(bn, en):
    return en  # Termux cannot draw Bangla


def ask(bn, en):
    return input(t(bn, en) + ": ").strip()


def yes(bn, en):
    return ask(bn + " (y/N)", en + " (y/N)").lower() in ("y", "yes", "হ্যাঁ")


def configured():
    from .providers import pool
    return DONE.exists() or bool(pool.providers(config.load()))


def _add_provider(key):
    from . import provider_cmd as pc
    _, name, base, default, where = catalog.info(key)
    print("\n%s\n%s https://%s" % (name, t("কী নিন:", "Get a key:"), where))
    secret = getpass.getpass(t("API কী পেস্ট করুন (দেখা যাবে না), Enter = বাদ: ",
                               "Paste the API key (hidden), Enter = skip: ")).strip().strip("\"'")
    if not secret:
        return None
    try:
        models = pc.prepare(key, secret, base)
    except ValueError as e:
        print(t("হলো না: ", "Failed: ") + str(e))
        return None
    model = default if not models or default in models else pc._auto_model(key, models)
    for i, m in enumerate(models[:25], 1):
        print("%2d) %s" % (i, m))
    pick = ask("মডেল নম্বর বা নাম (Enter = %s)" % (model or "-"), "Model number or name (Enter = %s)" % (model or "-"))
    if pick.isdigit() and 1 <= int(pick) <= len(models[:25]):
        model = models[int(pick) - 1]
    elif pick:
        model = pick
    if not model:
        print(t("মডেল বাছা হয়নি।", "No model chosen."))
        return None
    saved = pc.commit(key, secret, base, model)
    print(t("যুক্ত হলো: ", "Added: ") + "%s (%s)" % (saved, model))
    return saved


def providers_step():
    added = []
    while True:
        print("\n" + t("== AI মডেল API ==", "== AI model API =="))
        for i, row in enumerate(catalog.EVERY, 1):
            if i == len(catalog.NAMED) + 1:
                print(t("-- আরও ১৫টি --", "-- 15 more --"))
            print("%2d) %s" % (i, row[1]))
        pick = ask("নম্বর দিন (Enter = পরের ধাপ)", "Type a number (Enter = next step)")
        if not pick:
            break
        if pick.isdigit() and 1 <= int(pick) <= len(catalog.EVERY):
            name = _add_provider(catalog.EVERY[int(pick) - 1][0])
            if name:
                added.append(name)
    cfg = config.load()
    rows = cfg.get("providers", [])
    if len(rows) > 1:
        print("\n" + t("কোড লেখার জন্য কোন AI আগে ব্যবহার হবে?", "Which AI should be tried first for code?"))
        for i, p in enumerate(rows, 1):
            print("%2d) %s (%s)" % (i, p["name"], p["model"]))
        pick = ask("নম্বর (Enter = বাদ)", "Number (Enter = skip)")
        if pick.isdigit() and 1 <= int(pick) <= len(rows):
            for i, p in enumerate(rows, 1):
                tags = [x for x in p.get("tags", []) if x != "code"]
                p["tags"] = tags + (["code"] if i == int(pick) else [])
            config.save(cfg)


def local_step():
    from . import localmodels
    localmodels.menu("en")


def telegram_step():
    from .telegram_bot import cmd_telegram
    cmd_telegram(["setup"])


def avachat_step():
    from .channels import appchat
    appchat.command(["setup"])


def whatsapp_step():
    from .whatsapp_bot import main
    main(["setup"])


def discord_step():
    from .discord_bot import setup
    setup()


def github_step():
    from .github_cmd import cmd_github
    cmd_github([])


def email_step():
    from . import email_config
    email_config.setup()


def x_step():
    from . import xapi
    print("\n== X (x.com) ==\n" + t(
        "developer.x.com এ অ্যাপ বানান, অনুমতি 'Read and write' করুন, তারপর ৪টি কী দিন।\n"
        "পোস্ট করতে X টাকা/ক্রেডিট চাইতে পারে।",
        "Create an app at developer.x.com, set 'Read and write', then paste the 4 keys.\n"
        "X may charge credits for posting."))
    values = [getpass.getpass(label + ": ").strip() for label in
              ("API Key", "API Key Secret", "Access Token", "Access Token Secret")]
    if not all(values):
        return print(t("বাদ দেওয়া হলো।", "Skipped."))
    xapi.save(values)
    try:
        print(xapi.me())
    except (OSError, ValueError, KeyError) as e:
        print(t("কী সেভ হলো, কিন্তু যাচাই হয়নি: ", "Saved, but the check failed: ") + str(e))


def google_step():
    from . import google_account
    google_account.setup("en")


def browser_step():
    from .engine import browser
    if browser.binary():
        return print(t("ব্রাউজার আছে: ", "Browser found: ") + browser.binary())
    if not shutil.which("pkg"):
        return print(t("chromium নিজে ইনস্টল করুন।", "Please install chromium yourself."))
    if yes("পূর্ণ ব্রাউজার (chromium, কয়েকশ MB) ইনস্টল করব?", "Install the full browser (chromium, a few hundred MB)?"):
        subprocess.call(["pkg", "install", "-y", "x11-repo"])
        subprocess.call(["pkg", "install", "-y", "chromium"])
        print(t("হলো।", "Done.") if browser.binary() else t("ইনস্টল হয়নি।", "It did not install."))


def spider_step():
    from .engine import spider
    on = yes("পেছনে সবসময় ওয়েব ঘুরে নিজের ইনডেক্স বড় করবে? (ডাটা ও ব্যাটারি খরচ হয়)",
             "Keep crawling the web in the background to grow the index? (uses data and battery)")
    spider.switch(on)


STEPS = (
    ("AI মডেল API", "AI model API", providers_step),
    ("ফোনে ফ্রি মডেল ইনস্টল", "Install a free model on this device", local_step),
    ("Telegram", "Telegram", telegram_step),
    ("Ava Chat অ্যাপ", "Ava Chat app", avachat_step),
    ("WhatsApp", "WhatsApp", whatsapp_step),
    ("Discord", "Discord", discord_step),
    ("GitHub", "GitHub", github_step),
    ("ইমেইল", "Email", email_step),
    ("X (x.com)", "X (x.com)", x_step),
    ("Google অ্যাকাউন্ট ও Console", "Google account and Console", google_step),
    ("পূর্ণ ওয়েব ব্রাউজার", "Full web browser", browser_step),
    ("পেছনের ওয়েব ক্রলার", "Background web crawler", spider_step),
)


def _run(step):
    try:
        step()
    except (KeyboardInterrupt, EOFError):
        print("\n" + t("বাদ দেওয়া হলো।", "Skipped."))
    except SystemExit:
        pass
    except Exception as e:  # one failing step must not stop the setup
        print(t("এই ধাপে সমস্যা: ", "Problem in this step: ") + "%s: %s" % (type(e).__name__, str(e)[:200]))


def run(args=()):
    try:
        print("== AVA setup ==\nAVA reply language:\n1) Bangla\n2) English")
        _lang[0] = "en" if input("Language [1]: ").strip() == "2" else "bn"
        cfg = config.load()
        cfg["language"] = _lang[0]
        config.save(cfg)
        if not configured() or "--all" in args:
            for bn, en, step in STEPS:
                if yes(bn + " সেটআপ করবেন?", "Set up " + en + "?"):
                    _run(step)
        while True:
            print("\n" + t("== সেটআপ মেনু ==", "== Setup menu =="))
            for i, (bn, en, _) in enumerate(STEPS, 1):
                print("%2d) %s" % (i, t(bn, en)))
            pick = ask("নম্বর (Enter = শেষ)", "Number (Enter = finish)")
            if not pick:
                break
            if pick.isdigit() and 1 <= int(pick) <= len(STEPS):
                _run(STEPS[int(pick) - 1][2])
    except (KeyboardInterrupt, EOFError):
        print()
        return 1
    HOME.mkdir(parents=True, exist_ok=True)
    DONE.write_text("1")
    print(t("সেটআপ শেষ। চালু করতে: ava-run  |  কথা বলতে: ava chat",
            "Setup finished. Start: ava-run  |  Talk: ava chat"))
    return 0


# ALL_MODELS: full model list with search and pages
def _add_provider(key):
    from . import modelpick
    return modelpick.add_provider(key)
