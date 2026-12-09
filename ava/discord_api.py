"""Tiny Discord REST client (no extra packages needed)."""
import json
import os
import time
import urllib.error
import urllib.request

from .cronlib import HOME

API = os.environ.get("AVA_DISCORD_BASE", "https://discord.com/api/v10")
FILE = HOME / "discord.json"
UA = "DiscordBot (https://github.com/AlaminXLabs/ava, 0.1)"
DEFAULT = {"token": "", "owner_id": "", "dm_channel": "", "offsets": {},
           "reply_channels": [], "report": True}


class DiscordError(Exception):
    def __init__(self, msg, status=0):
        Exception.__init__(self, msg)
        self.status = status


def load():
    try:
        data = json.loads(FILE.read_text())
    except (OSError, ValueError):
        data = {}
    out = dict(DEFAULT)
    out.update(data)
    return out


def save(cfg):
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=1))
    os.chmod(str(tmp), 0o600)
    os.replace(str(tmp), str(FILE))


def call(token, method, path, payload=None, tries=4):
    headers = {"Authorization": "Bot " + token, "User-Agent": UA}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    for _ in range(tries):
        req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read().decode()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            try:
                info = json.loads(body)
            except ValueError:
                info = {}
            if e.code == 429:
                time.sleep(min(float(info.get("retry_after", 2)), 30) + 0.2)
                continue
            raise DiscordError("HTTP %s: %s" % (e.code, str(info.get("message", body))[:200]), e.code)
        except urllib.error.URLError as e:
            raise DiscordError("network error: %s" % e.reason)
    raise DiscordError("rate limited too long", 429)


def me(token):
    return call(token, "GET", "/users/@me")


def dm_channel(token, user_id):
    return call(token, "POST", "/users/@me/channels", {"recipient_id": str(user_id)})["id"]


def text_channels(token):
    """All readable text channels in every server the bot is in."""
    rows = []
    for g in call(token, "GET", "/users/@me/guilds"):
        try:
            chans = call(token, "GET", "/guilds/%s/channels" % g["id"])
        except DiscordError:
            continue
        for c in chans:
            if c.get("type") in (0, 5):
                rows.append({"id": c["id"], "name": c["name"], "guild": g["name"]})
    return rows


def messages(token, channel, after=None, limit=50):
    q = "?limit=%d" % limit + ("&after=%s" % after if after else "")
    rows = call(token, "GET", "/channels/%s/messages%s" % (channel, q))
    return sorted(rows, key=lambda m: int(m["id"]))


def send(token, channel, text):
    text = str(text) or "(empty)"
    for i in range(0, len(text), 1900):
        call(token, "POST", "/channels/%s/messages" % channel, {"content": text[i:i + 1900]})


def resolve(token, ref, chans=None):
    """Channel id from '#name', 'name' or an id."""
    ref = str(ref).strip()
    if ref.isdigit():
        return ref
    chans = chans if chans is not None else text_channels(token)
    hits = [c for c in chans if c["name"].lower() == ref.lstrip("#").lower()]
    if not hits:
        raise DiscordError("no channel named %s" % ref)
    if len(hits) > 1:
        raise DiscordError("several channels named %s; use the id" % ref)
    return hits[0]["id"]
