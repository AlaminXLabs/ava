"""One sub-agent per extra bot, all sharing AVA's knowledge; bots can discuss a topic."""
import json
import os
import sys
import threading
import time

from . import config, memorydb, offline
from .core.agent import Agent
from .cronlib import HOME
from .providers import pool
from .providers import telegram as tg

FILE = HOME / "whatsapp" / "bots.json"


def bots():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}


def save_bots(data):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(data, ensure_ascii=False))
    os.chmod(FILE, 0o600)


def _history_file(name):
    return HOME / ("bot_%s.json" % name)


def history(name):
    try:
        return json.loads(_history_file(name).read_text())
    except (OSError, ValueError):
        return []


def keep(name, items):
    HOME.mkdir(parents=True, exist_ok=True)
    _history_file(name).write_text(json.dumps(items[-200:], ensure_ascii=False))
    os.chmod(_history_file(name), 0o600)


def persona(name, info):
    return ("You are the sub-agent of the bot '%s'. Your specialty: %s. You work for AVA's "
            "main agent and may use all of the shared knowledge. Answer shortly."
            % (name, info.get("role") or "general help"))


def make_agent(name, info):
    cfg = config.load()
    agent = Agent(cfg["openrouter"]["api_key"], cfg["openrouter"]["model"],
                  history=history(name), language=cfg["language"],
                  on_change=lambda items: keep(name, items), chat_fn=pool.make_chat_fn())
    agent.system_prompt += "\n\n" + persona(name, info)
    agent.source = "bot-" + name
    return agent


def think(name, info, topic, said, data_only):
    """One turn in a discussion."""
    if data_only:
        docs = offline.stored(topic, "owner")
        docs += [(name, str(m.get("content", ""))) for m in history(name)[-40:]
                 if m.get("role") == "assistant"]
        found = [f for f in offline.best_sentences(topic, docs, 12) if f[0] not in said]
        return offline.quote(found[:2]) if found else "এ নিয়ে আমার ডাটায় নতুন কিছু নেই।"
    prompt = ("%s\n\n%s\n\nTOPIC: %s\n\nDISCUSSION SO FAR:\n%s\n\nAdd one short, new point in "
              "Bengali. Correct mistakes if you see any." % (
                  persona(name, info), memorydb.context_for(topic), topic, said or "(none)"))
    return str(pool.make_chat_fn()([{"role": "user", "content": prompt}]))[:1200]


def discuss(names, topic, data_only, post, rounds=2):
    known, said = bots(), ""
    for _ in range(rounds):
        for name in names[:4]:
            try:
                point = think(name, known[name], topic, said, data_only)
            except Exception as e:
                point = "(উত্তর দিতে পারিনি: %s)" % type(e).__name__
            said += "\n%s: %s" % (name, point)
            post("🤖 %s:\n%s" % (name, point))
    if not data_only:
        try:
            end = pool.make_chat_fn()([{"role": "user", "content":
                "You are the main agent. Give the final decision in short Bengali.\n"
                "TOPIC: %s\n%s" % (topic, said[-6000:])}])
            post("🧠 মেইন এজেন্টের সিদ্ধান্ত:\n%s" % str(end)[:2000])
        except Exception as e:
            post("সিদ্ধান্ত দিতে পারিনি: %s" % type(e).__name__)
    memorydb.log("work", "owner", "knowledge", "discussion on %s:%s" % (topic, said[:3000]))


def serve(name):
    offset, agent = 0, None
    while name in bots():
        info = bots()[name]
        owners = (config.load().get("telegram") or {}).get("allowed_user_ids") or []
        try:
            updates = tg.call(info["token"], "getUpdates",
                              {"offset": offset, "timeout": 30}, timeout=45, tries=1)
        except tg.TelegramError:
            time.sleep(10)
            continue
        for u in updates:
            offset = u["update_id"] + 1
            m = u.get("message") or {}
            who = m.get("from", {})
            if who.get("is_bot") or who.get("id") not in owners or not m.get("text"):
                continue
            chat = m["chat"]["id"]
            try:
                if m["text"] == "/start":
                    reply = "আমি %s এজেন্ট। বলুন কী করতে হবে।" % name
                else:
                    agent = agent or make_agent(name, info)
                    tg.call(info["token"], "sendChatAction",
                            {"chat_id": chat, "action": "typing"}, tries=1)
                    reply = agent.say(m["text"])
                tg.send_message(info["token"], chat, reply)
            except Exception as e:
                try:
                    tg.send_message(info["token"], chat, "সমস্যা হয়েছে: %s" % type(e).__name__)
                except tg.TelegramError:
                    pass


def main():
    running = {}
    print("Bot agents running.", flush=True)
    try:
        while True:
            for name in bots():
                if name not in running or not running[name].is_alive():
                    running[name] = threading.Thread(target=serve, args=(name,), daemon=True)
                    running[name].start()
            time.sleep(20)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
