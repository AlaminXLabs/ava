"""Chooses which model answers: working paid models first, then free ones, then the phone's.

It only changes the ORDER of your providers. Switching on errors, pauses and the local
fallback stay as they were.
"""
import json
import os
import threading
import time

from .. import config

FILE = config.HOME / "smart.json"
NOW = threading.local()
TASKS = ("chat", "code", "reasoning", "long")
BANGLA_CODE = ("কোড", "এরর", "পাইথন", "জাভা", "স্ক্রিপ্ট", "প্রোগ্রাম", "বাগ")
BANGLA_REASON = ("কেন", "পরিকল্পনা", "বিশ্লেষণ", "তুলনা", "হিসাব", "ব্যাখ্যা", "গবেষণা")
PAID_NAMES = ("openai", "anthropic")
LONG_CHARS = 16000


def load():
    try:
        data = json.loads(FILE.read_text())
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    data.setdefault("providers", {})
    data.setdefault("on", True)
    return data


def save(data):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(FILE) + ".tmp"
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, str(FILE))


def task_of(messages, pool):
    rest = [m for m in messages if m.get("role") != "system"]
    if sum(len(str(m.get("content", ""))) for m in rest) > LONG_CHARS:
        return "long"
    text = next((str(m["content"]) for m in reversed(rest) if m.get("role") == "user"
                 and not str(m["content"]).startswith("TOOL RESULT:")), "")
    if any(w in text for w in BANGLA_CODE):
        return "code"
    if any(w in text for w in BANGLA_REASON):
        return "reasoning"
    return pool.classify_task(messages)


def tier_of(p, info):
    """paid, free or local. `ava.smart tier` overrides the guess."""
    if info.get("tier"):
        return info["tier"]
    name, kind = str(p.get("name", "")).lower(), str(p.get("type", "")).lower()
    if name == "local":
        return "local"
    if str(p.get("model", "")).endswith(":free"):
        return "free"
    if kind == "openrouter" or any(n in name for n in PAID_NAMES):
        return "paid"
    return "free"


def expand(rows, data):
    """Add the per-task and free backup models as extra entries of the same provider."""
    out = []
    for p in rows:
        info = data["providers"].get(p["name"], {})
        seen = {p["model"]}
        out.append(dict(p, _base=p["name"]))
        for task, model in sorted(info.get("models", {}).items()):
            if model not in seen:
                seen.add(model)
                out.append(dict(p, name="%s#%s" % (p["name"], task), model=model,
                                _base=p["name"], _only=None if task == "chat" else task, tags=list(p.get("tags", []))))
    return out


def order(rows, task, data=None, now=None):
    data = data or load()
    now = now or time.time()

    def key(p):
        info = data["providers"].get(p["name"], {})
        down = info.get("ok") is False and now - info.get("checked", 0) < 6 * 3600
        only = p.get("_only")
        base = data["providers"].get(p.get("_base"), {})
        if not info.get("tier") and base.get("tier") and not str(p["model"]).endswith(":free"):
            info = dict(info, tier=base["tier"])
        rank = {"paid": 0, "free": 1, "local": 2}.get(tier_of(p, info), 1)
        score = info.get("score", {}).get(task, 0)
        fit = 0 if only == task else 1
        return (down, rank, -score, fit, info.get("latency", 9.0))

    usable = [p for p in expand(rows, data) if p.get("_only") in (None, task)]
    return sorted(usable, key=key)


def attach(pool):
    plain_providers, plain_cloud, plain_call = pool.providers, pool._cloud_chat, pool._call

    def providers(cfg):
        rows = plain_providers(cfg)
        task = getattr(NOW, "task", None)
        if not task:
            return rows
        try:
            return order(rows, task)
        except (TypeError, ValueError, KeyError, AttributeError):
            return rows

    def cloud(cfg, messages, notify=None):
        NOW.task = task_of(messages, pool) if load()["on"] else None
        try:
            return plain_cloud(cfg, messages, notify)
        finally:
            NOW.task = None

    def call(p, messages):
        reply = plain_call(p, messages)
        task = getattr(NOW, "task", None)
        if task and reply and reply.strip():
            data = load()
            data["last"] = {"name": p["name"], "task": task, "model": p.get("model"), "rated": False}
            save(data)
        return reply

    pool.providers, pool._cloud_chat, pool._call = providers, cloud, call


# FAST_ORDER
import sys
from .. import speed as _speed
_speed.attach(sys.modules[__name__])
