import getpass
import sys

from . import config, email_config
from .banner import banner
from .core.agent import Agent
from .provider_cmd import addkey_from_text, cmd_provider
from .providers import pool
from .memory import store
from .github_cmd import cmd_github
from .telegram_bot import cmd_telegram
from .publish import cmd_publish
from .providers import openrouter as orr


def _mask(s):
    return (s[:6] + "..." + s[-4:]) if len(s) > 12 else ("set" if s else "NOT SET")


def _ask_new_key():
    for _ in range(3):
        key = getpass.getpass("OpenRouter API key (hidden, paste then press Enter): ").strip()
        key = key.strip("\"'")
        if not key:
            print("Nothing pasted, try again.")
            continue
        if not key.startswith("sk-or-"):
            print("This does not look like an OpenRouter key (should start with sk-or-).")
            continue
        try:
            orr.check_key(key)
        except orr.ProviderError as e:
            print("Key rejected:", e)
            continue
        print("Key is valid.")
        return key
    return ""


def _pick_model():
    try:
        models = orr.free_models()
    except orr.ProviderError as e:
        print("Could not fetch model list:", e)
        return ""
    if not models:
        print("No free models found.")
        return ""
    show = models[:25]
    print("\nFree models:")
    for i, m in enumerate(show, 1):
        print("%2d) %s" % (i, m))
    pick = input("\nType a number: ").strip()
    if pick.isdigit() and 1 <= int(pick) <= len(show):
        return show[int(pick) - 1]
    print("Invalid number.")
    return ""


def cmd_setup(args):
    cfg = config.load()
    o = cfg["openrouter"]
    reset = "--reset" in args
    print("== AVA setup ==")

    if o["api_key"] and not reset:
        try:
            orr.check_key(o["api_key"])
            print("Using saved key:", _mask(o["api_key"]))
        except orr.ProviderError as e:
            print("Saved key no longer works:", e)
            o["api_key"] = ""
    else:
        o["api_key"] = ""

    if not o["api_key"]:
        key = _ask_new_key()
        if not key:
            print("Setup stopped. Run again: ava setup")
            return 1
        o["api_key"] = key
        config.save(cfg)

    if o["model"] and not reset:
        print("Using saved model:", o["model"])
    else:
        model = _pick_model()
        if not model:
            print("Setup stopped. Run again: ava setup")
            return 1
        o["model"] = model

    config.save(cfg)
    print("\nAll set. Saved in:", config.CONFIG_FILE)
    print("To change key or model later: ava setup --reset")
    return 0


def cmd_models():
    try:
        for m in orr.free_models():
            print(m)
    except orr.ProviderError as e:
        print("Error:", e)
        return 1
    return 0


def _make_approver():
    state = {"auto": False}

    def approver(tool, summary, level, reason):
        if level == "ask" and state["auto"]:
            return True
        tag = "!! DANGEROUS !! " if level == "danger" else ""
        print("\n[approval needed] %s%s" % (tag, reason))
        print("  %s: %s" % (tool, summary))
        if level == "danger":
            prompt = "  Run it? [y]es / [N]o: "
        else:
            prompt = "  Run it? [y]es / [N]o / [a]lways (normal commands, this session): "
        ans = input(prompt).strip().lower()
        if ans in ("a", "always") and level != "danger":
            state["auto"] = True
            return True
        return ans in ("y", "yes")

    return approver


def _show_event(msg):
    print("  [tool] " + msg)


def _new_agent(cfg):
    o = cfg["openrouter"]
    return Agent(
        o["api_key"],
        o["model"],
        approver=_make_approver(),
        on_event=_show_event,
        history=store.load_history(),
        language=cfg["language"],
        on_change=store.save_history,
        chat_fn=pool.make_chat_fn(lambda m: print("  " + m)),
    )


def _ready(cfg):
    if not pool.providers(cfg):
        print("Run first: ava setup  (or: ava provider add)")
        return False
    return True


def cmd_ask(text):
    cfg = config.load()
    if not _ready(cfg):
        return 1
    try:
        reply = _new_agent(cfg).say(text)
    except orr.ProviderError as e:
        print("Error:", e)
        return 1
    print(reply)
    return 0


def cmd_chat():
    cfg = config.load()
    if not _ready(cfg):
        return 1
    agent = _new_agent(cfg)
    print(banner())
    print("AVA chat | model:", agent.model, "| language:", agent.language)
    print("Commands: /clear  /lang bn|en  /model  /exit")
    if agent.history:
        print("Resumed %d saved messages. Use /clear to start fresh." % len(agent.history))
    while True:
        try:
            text = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye.")
            return 0
        if not text:
            continue
        if text in ("/exit", "/quit"):
            print("Bye.")
            return 0
        if text.startswith("/addkey"):
            print(addkey_from_text(text))
            continue
        if text == "/clear":
            agent.clear()
            print("History cleared.")
            continue
        if text == "/model":
            print(agent.model)
            continue
        if text.startswith("/lang"):
            parts = text.split()
            if len(parts) == 2 and parts[1] in ("bn", "en"):
                cfg["language"] = parts[1]
                config.save(cfg)
                agent.set_language(parts[1])
                print("Language set to", parts[1])
            else:
                print("Use: /lang bn   or   /lang en")
            continue
        try:
            print("\nava> " + agent.say(text))
        except orr.ProviderError as e:
            print("Error:", e)


def cmd_lang(args):
    cfg = config.load()
    if not args:
        print("Language:", cfg["language"])
        return 0
    if args[0] not in ("bn", "en"):
        print("Use: ava lang bn   or   ava lang en")
        return 1
    cfg["language"] = args[0]
    config.save(cfg)
    print("Language set to", args[0])
    return 0


def cmd_forget():
    store.clear_history()
    print("Saved conversation deleted.")
    return 0


def cmd_status():
    cfg = config.load()
    print("Home   :", config.HOME)
    print("Key    :", _mask(cfg["openrouter"]["api_key"]))
    print("Model  :", cfg["openrouter"]["model"] or "NOT SET")
    print("Language:", cfg["language"])
    print("Saved messages:", len(store.load_history()))
    print("Providers:", len(pool.providers(cfg)), "(ava provider list)")
    print("GitHub :", cfg["github"]["user"] or "NOT CONNECTED")
    print("Telegram token:", _mask(cfg["telegram"]["token"]))
    return 0


def main():
    a = sys.argv[1:]
    if (not a or a[0] == "chat") and sys.stdin.isatty():
        from . import wizard
        if not wizard.configured():
            wizard.run()
            if not a:
                return 0
    if not a or a[0] in ("-h", "--help", "help"):
        print('ava setup [--reset] | chat | ask "question" | github [--reset|--remove]')
        print('     lang bn|en | forget | models | status | provider | telegram | email setup|status|remove | publish [name]')
        return 0
    if a[0] == "run":
        if len(a) > 1:
            print("Usage: ava run")
            return 1
        from .channels import appchat
        appchat.show(appchat.setup())
        from .runall import run
        return run()

    if a[0] == "setup":
        if "--reset" in a:
            return cmd_setup(a[1:])
        from . import wizard
        return wizard.run(a[1:])
    if a[0] == "github":
        return cmd_github(a[1:])
    if a[0] == "publish":
        return cmd_publish(a[1:])
    if a[0] == "telegram":
        return cmd_telegram(a[1:])
    if a[0] == "app":
        from .channels import appchat
        return appchat.command(a[1:])
    if a[0] == "email":
        if len(a) == 1 or a[1] in ("help", "--help"):
            print("Usage: ava email setup|status|test|remove")
            return 0
        if a[1] == "setup":
            return email_config.setup()
        if a[1] == "status":
            return email_config.status()
        if a[1] == "test":
            return email_config.test_connection()
        if a[1] == "remove":
            return email_config.remove()
        print("Usage: ava email setup|status|test|remove")
        return 1
    if a[0] == "provider":
        return cmd_provider(a[1:])
    if a[0] == "chat":
        from .channels import appchat
        appchat.start_with_agent()
        return cmd_chat()
    if a[0] == "lang":
        return cmd_lang(a[1:])
    if a[0] == "forget":
        return cmd_forget()
    if a[0] == "models":
        return cmd_models()
    if a[0] == "status":
        return cmd_status()
    if a[0] == "capabilities":
        from .core.capabilities import main as capabilities_main
        return capabilities_main(a[1:])
    if a[0] == "ask" and len(a) > 1:
        return cmd_ask(" ".join(a[1:]))
    print("Unknown command. Run: ava help")
    return 1


# NICE_CHAT
def cmd_chat():
    from .chatui import cmd_chat as nice_chat
    return nice_chat()
