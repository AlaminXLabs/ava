import inspect
import os
import re
import time

from .. import config, envkeys
from . import compat
from . import openrouter as orr

PRESETS = {
    "openrouter": ("https://openrouter.ai/api/v1", ()),
    "groq": ("https://api.groq.com/openai/v1", ("llama-3.3-70b",)),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", ("flash",)),
    "mistral": ("https://api.mistral.ai/v1", ("small",)),
    "deepseek": ("https://api.deepseek.com", ("chat",)),
    "cerebras": ("https://api.cerebras.ai/v1", ("llama",)),
    "openai": ("https://api.openai.com/v1", ("mini",)),
    "nvidia": ("https://integrate.api.nvidia.com/v1", ("nemotron",)),
    "together": ("https://api.together.xyz/v1", ("llama",)),
    "xai": ("https://api.x.ai/v1", ("grok",)),
    "custom": ("", ()),
}

_COOLDOWN = {}

CODE_WORDS = ("code", "script", "function", "bug", "debug", "error", "python",
              "java", "html", "css", "regex", "compile", "traceback", "def ")
REASON_WORDS = ("why", "plan", "analy", "compare", "explain", "calculate",
                "prove", "step by step", "strategy")


def classify_task(messages):
    text = ""
    for m in reversed(messages):
        if m["role"] == "user" and not m["content"].startswith("TOOL RESULT:"):
            text = m["content"].lower()
            break
    if any(w in text for w in CODE_WORDS):
        return "code"
    if any(w in text for w in REASON_WORDS):
        return "reasoning"
    return "chat"


def _resolve_env(p):
    """Fill 'env:NAME' keys and {NAME} parts of the address from environment variables."""
    p = dict(p)
    key = str(p.get("api_key", ""))
    if key.startswith("env:"):
        p["api_key"] = os.environ.get(key[4:], "")
    missing = []

    def sub(m):
        val = os.environ.get(m.group(1), "")
        if not val:
            missing.append(m.group(1))
        return val
    p["base_url"] = re.sub(r"\{([A-Z0-9_]+)\}", sub, str(p.get("base_url", "")))
    if missing:
        p["api_key"] = ""
    return p


def providers(cfg):
    envkeys.load_env()
    items = [_resolve_env(p) for p in cfg.get("providers", []) if isinstance(p, dict)]
    o = cfg.get("openrouter", {})
    if (o.get("api_key") and o.get("model")
            and not any(p.get("api_key") == o["api_key"] for p in items)):
        items.insert(0, {
            "name": "openrouter-main", "type": "openrouter",
            "base_url": PRESETS["openrouter"][0], "api_key": o["api_key"],
            "model": o["model"], "enabled": True, "tags": [],
        })
    return [p for p in items if p.get("api_key") and p.get("model")]


def _scrub(text, key):
    return text.replace(key, "***") if key else text


def _cooldown(err):
    s = err.status
    t = str(err).lower()
    if s in (401, 403):
        return 24 * 3600
    if s == 402 or "credit" in t or "billing" in t or "insufficient" in t:
        return 6 * 3600
    if s == 429 or "rate limit" in t or "too many" in t:
        if "day" in t:
            return 6 * 3600
        return max(err.retry_after, 120)
    if s == 404:
        return 3600
    if s == 400:
        return 300
    return 60


def _strict_switch(err):
    """New free-tier providers: switch only on rate limit, quota or a temporary server problem.
    Returns the pause in seconds, or None when the error must be shown to the user instead."""
    t = str(err).lower()
    s = err.status
    quota = s == 429 or "rate limit" in t or "quota" in t or "too many" in t
    if quota:
        if any(w in t for w in ("day", "daily", "neuron", "quota")):
            return 6 * 3600
        return max(err.retry_after, 120)
    if s in (500, 502, 503, 504) or s == 0:
        return 120
    return None


def _call(p, messages):
    """One request. The local model is started on demand and given more time."""
    kw = {}
    if p.get("name") == "local":
        from .. import modelcmd
        try:
            modelcmd.ensure(p["model"])
        except (RuntimeError, OSError) as e:
            raise compat.ApiError("local model: %s" % e)
        if "timeout" in inspect.signature(compat.chat).parameters:
            kw["timeout"] = 900
    return compat.chat(p["base_url"], p["api_key"], p["model"], messages, **kw)


def chat(cfg, messages, notify=None):
    plist = [p for p in providers(cfg) if p.get("enabled", True)]
    if not plist:
        raise orr.ProviderError("no providers configured. Run: ava provider add")
    task = classify_task(messages)
    plist.sort(key=lambda p: 0 if task in p.get("tags", []) else 1)
    now = time.time()
    ready = [p for p in plist if _COOLDOWN.get(p["name"], 0) <= now]
    if not ready:
        ready = sorted(plist, key=lambda p: _COOLDOWN.get(p["name"], 0))
    errors = []
    for p in ready:
        try:
            reply = _call(p, messages)
            if not reply.strip():
                raise compat.ApiError("empty reply")
            if notify and errors:
                notify("[switch] now using %s (%s)" % (p["name"], p["model"]))
            return reply
        except compat.ApiError as e:
            msg = _scrub(str(e), p["api_key"])[:140]
            if p.get("strict"):
                secs = _strict_switch(e)
                if secs is None:
                    raise orr.ProviderError("%s: %s (not a rate-limit or server problem, so I did not switch)" % (p["name"], msg))
            else:
                secs = _cooldown(e)
            _COOLDOWN[p["name"]] = time.time() + secs
            errors.append("%s: %s" % (p["name"], msg))
            if notify:
                notify("[switch] %s failed (%s). Pause %ds" % (p["name"], msg[:70], secs))
    raise orr.ProviderError("all providers failed: " + " | ".join(errors))


def make_chat_fn(notify=None):
    def fn(messages):
        return chat(config.load(), messages, notify)
    return fn


# LOCAL_FALLBACK: use the on-device model when asked, or when the cloud fails
_cloud_chat = chat


def chat(cfg, messages, notify=None):
    from .. import localllm
    mode = localllm.state().get("mode", "auto")
    if mode == "local" and localllm.installed() and localllm.start():
        return localllm.chat(messages)
    try:
        return _cloud_chat(cfg, messages, notify)
    except orr.ProviderError:
        if mode == "auto" and localllm.installed():
            try:
                if localllm.start():
                    return localllm.chat(messages)
            except (OSError, ValueError, KeyError):
                pass
        raise
