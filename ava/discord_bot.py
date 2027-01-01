"""ava-discord: AVA reads every server channel, reports to you, and acts only when you say so."""
import getpass
import json
import os
import sys
import time
import threading

from . import config, discord_api as D
from .core.agent import Agent
from .providers import openrouter as orr
from .providers import pool

HIST = config.HOME / "discord_history.json"
LOG = config.HOME / "discord_log.jsonl"
HELP = ("Commands (DM me here):\n/channels  list channels\n/say #channel text  post exactly this\n"
        "/autoreply on|off #channel  let me answer other people there\n/report on|off  digest of what people say\n"
        "/clear  forget our chat\nAnything else = a task for me (I ask before risky steps: yes / always / no)")
PLAIN = ("You are Padma, an AI agent by AlaminXLabs, replying in a Discord channel. "
         "Answer briefly and politely in the language of the message. You have no tools here.")


def _hist_load():
    try:
        return json.loads(HIST.read_text())
    except (OSError, ValueError):
        return []


def _hist_save(h):
    HIST.write_text(json.dumps(h[-200:], ensure_ascii=False))
    os.chmod(str(HIST), 0o600)


def _who(m):
    a = m.get("author", {})
    return a.get("global_name") or a.get("username") or "?"


def setup():
    print("Discord developer portal: create a bot, copy its token.")
    token = getpass.getpass("Bot token (hidden, paste then Enter): ").strip().strip("\"'")
    try:
        bot = D.me(token)
    except D.DiscordError as e:
        print("Token rejected:", e)
        return 1
    print("Bot found:", bot.get("username"))
    print("Your own Discord user ID: Settings > Advanced > Developer Mode ON, then long-press your profile > Copy User ID")
    owner = input("Your user ID (numbers): ").strip()
    if not owner.isdigit():
        print("That is not a number.")
        return 1
    try:
        dm = D.dm_channel(token, owner)
        D.send(token, dm, "AVA connected. I will read the servers I am in and report to you here. Send /help")
    except D.DiscordError as e:
        print("Could not DM you:", e)
        print("Share a server with the bot first, and allow DMs from server members.")
        return 1
    cfg = D.load()
    cfg.update({"token": token, "owner_id": owner, "dm_channel": dm})
    D.save(cfg)
    from . import grants as _g
    _g.setup_prompt("discord")
    print("Saved. Start with: ava-discord run")
    return 0


def _mk_approver(cfg, state):
    def approver(tool, summary, level, reason):
        if state["always"]:
            return True
        tag = "DANGEROUS! " if level == "danger" else ""
        D.send(cfg["token"], cfg["dm_channel"],
               "Approval needed. %s%s\n%s: %s\nReply: yes (this step) / always (rest of this task) / anything else = no. Waits 3 min."
               % (tag, reason, tool, summary[:600]))
        end = time.time() + 180
        while time.time() < end:
            time.sleep(3)
            try:
                rows = D.messages(cfg["token"], cfg["dm_channel"], cfg["offsets"].get(cfg["dm_channel"]))
            except D.DiscordError:
                continue
            for m in rows:
                cfg["offsets"][cfg["dm_channel"]] = m["id"]
                if m["author"]["id"] != cfg["owner_id"]:
                    continue
                ans = m.get("content", "").strip().lower()
                if ans == "always":
                    state["always"] = True
                return ans in ("yes", "y", "always")
        D.send(cfg["token"], cfg["dm_channel"], "No reply, cancelled.")
        return False
    from . import grants as _g
    return _g.wrap("discord", approver)


def _owner_task(cfg, text, agent_box):
    state = {"always": False}
    full = config.load()
    o = full.get("openrouter", {})

    def event(msg):
        if msg.startswith(("->", "!!")):
            try:
                D.send(cfg["token"], cfg["dm_channel"], "[tool] " + msg[:300])
            except D.DiscordError:
                pass
    agent = Agent(o.get("api_key", ""), o.get("model", ""), approver=_mk_approver(cfg, state),
                  on_event=event, history=_hist_load(), language=full.get("language", "en"),
                  on_change=_hist_save, chat_fn=pool.make_chat_fn())
    try:
        reply = agent.say(text)
    except orr.ProviderError as e:
        reply = "Error: %s" % e
    D.send(cfg["token"], cfg["dm_channel"], reply)


def _owner_command(cfg, text, chans):
    t = text.strip()
    low = t.lower()
    if low == "/help":
        return HELP
    if low == "/channels":
        return "\n".join("%s / #%s (%s)%s" % (c["guild"], c["name"], c["id"],
                         " [auto-reply]" if c["id"] in cfg["reply_channels"] else "") for c in chans) or "(none)"
    if low.startswith("/say "):
        ref, _, body = t[5:].strip().partition(" ")
        D.send(cfg["token"], D.resolve(cfg["token"], ref, chans), body)
        return "Sent."
    if low.startswith("/autoreply "):
        parts = t.split()
        if len(parts) != 3 or parts[1] not in ("on", "off"):
            return "Use: /autoreply on #channel"
        cid = D.resolve(cfg["token"], parts[2], chans)
        rc = [c for c in cfg["reply_channels"] if c != cid]
        if parts[1] == "on":
            rc.append(cid)
        cfg["reply_channels"] = rc
        return "Auto-reply %s for %s" % (parts[1], parts[2])
    if low in ("/report on", "/report off"):
        cfg["report"] = low.endswith("on")
        return "Report %s" % ("on" if cfg["report"] else "off")
    if low == "/clear":
        _hist_save([])
        return "History cleared."
    return None


def _others(cfg, ch, rows, botid, lines):
    for m in rows:
        a = m.get("author", {})
        if a.get("id") == botid or a.get("bot"):
            continue
        txt = m.get("content", "") or ("[%d attachment(s)]" % len(m.get("attachments", [])))
        lines.append("[%s/#%s] %s: %s" % (ch["guild"], ch["name"], _who(m), txt[:300]))
        with open(str(LOG), "a") as f:
            f.write(json.dumps({"t": time.time(), "channel": ch["id"], "user": _who(m), "text": txt}, ensure_ascii=False) + "\n")
        if ch["id"] in cfg["reply_channels"] and m.get("content"):
            try:
                ans = pool.make_chat_fn()([{"role": "system", "content": PLAIN},
                                           {"role": "user", "content": m["content"][:1500]}])
                D.send(cfg["token"], ch["id"], ans)
            except (orr.ProviderError, D.DiscordError) as e:
                lines.append("(could not auto-reply: %s)" % str(e)[:100])




def _presence_gateway(token):
    """Maintain Discord Gateway connection and Online presence."""
    import discord

    intents = discord.Intents.none()
    intents.guilds = True
    client = discord.Client(intents=intents)

    @client.event
    async def on_ready():
        try:
            await client.change_presence(
                status=discord.Status.online,
                activity=discord.Game(name="AVA AI Agent")
            )
            print("Discord Gateway connected: ONLINE")
        except Exception as e:
            print("Presence update failed:", e)

    try:
        client.run(token, log_handler=None)
    except Exception as e:
        print("Discord Gateway error:", e)


def _start_presence_gateway(token):
    thread = threading.Thread(
        target=_presence_gateway,
        args=(token,),
        name="AVA-Discord-Gateway",
        daemon=True
    )
    thread.start()
    return thread


def run(max_loops=None, interval=5):
    cfg = D.load()
    if not cfg["token"]:
        print("Run first: ava-discord setup")
        return 1
    botid = D.me(cfg["token"])["id"]
    chans, refreshed, n = [], 0, 0
    print("AVA Discord running. Ctrl+C to stop.")
    _start_presence_gateway(cfg["token"])
    while max_loops is None or n < max_loops:
        n += 1
        try:
            if time.time() - refreshed > 300:
                chans, refreshed = D.text_channels(cfg["token"]), time.time()
            lines = []
            for ch in chans:
                try:
                    first = ch["id"] not in cfg["offsets"]
                    rows = D.messages(cfg["token"], ch["id"], cfg["offsets"].get(ch["id"]), 1 if first else 50)
                except D.DiscordError:
                    continue
                if rows:
                    cfg["offsets"][ch["id"]] = rows[-1]["id"]
                if rows and not first:
                    _others(cfg, ch, rows, botid, lines)
            if lines and cfg["report"]:
                D.send(cfg["token"], cfg["dm_channel"], "\n".join(lines[:25]) + ("\n(+%d more)" % (len(lines) - 25) if len(lines) > 25 else ""))
            dm = cfg["dm_channel"]
            if dm not in cfg["offsets"]:
                last = D.messages(cfg["token"], dm, None, 1)
                cfg["offsets"][dm] = last[-1]["id"] if last else "0"
            for m in D.messages(cfg["token"], dm, cfg["offsets"].get(dm)):
                if int(m["id"]) <= int(cfg["offsets"].get(dm) or 0):
                    continue
                cfg["offsets"][dm] = m["id"]
                if m["author"]["id"] != cfg["owner_id"] or not m.get("content"):
                    continue
                try:
                    out = _owner_command(cfg, m["content"], chans)
                    if out is None:
                        _owner_task(cfg, m["content"], None)
                    else:
                        D.send(cfg["token"], dm, out)
                except D.DiscordError as e:
                    D.send(cfg["token"], dm, "Error: %s" % e)
            D.save(cfg)
        except D.DiscordError as e:
            print("Discord error:", e)
            time.sleep(15)
        except KeyboardInterrupt:
            D.save(cfg)
            print("\nStopped.")
            return 0
        time.sleep(interval)
    return 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["setup"]:
        return setup()
    if a[:1] in (["run"], []):
        try:
            return run()
        except KeyboardInterrupt:
            print("\nStopped.")
            return 0
    print("ava-discord setup | run")
    return 1


if __name__ == "__main__":
    sys.exit(main())
