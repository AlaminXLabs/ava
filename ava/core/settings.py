"""AVA unified settings view (Phase 1, step 2).

READ-ONLY. It never writes config.json, never changes the provider, model,
keys or base URLs. It adds defaults for future sections (research, security,
gateway, ...) and offers a safe, secret-masked view plus a config check.
Python 3.8 compatible, standard library only.
"""
import copy

from .. import config

NEW_DEFAULTS = {
    "core": {"max_steps": 12, "verify_results": True},
    "research": {"providers": ["duckduckgo", "bing", "mojeek", "wikipedia"],
                 "max_pages": 5},
    "security": {"approve_new_tools": True, "approve_new_skills": True,
                 "audit_log": True},
    "gateway": {"enabled": False, "channels": ["telegram", "discord"]},
    "plugins": {"enabled": False},
    "mcp": {"enabled": False, "servers": []},
    "automation": {"heartbeat_minutes": 0},
    "media": {"enabled": False},
}
SECRET_WORDS = ("token", "api_key", "key", "secret", "password", "pass")


def _is_secret(name):
    low = str(name).lower()
    return any(w in low for w in SECRET_WORDS)


def raw():
    """The config exactly as AVA loads it today (old behaviour, untouched)."""
    return config.load()


def section(name):
    """Stored values for a section, filled with defaults for missing keys."""
    out = copy.deepcopy(NEW_DEFAULTS.get(name, {}))
    stored = raw().get(name)
    if isinstance(stored, dict):
        out.update(stored)
    return out


def _secrets(value, name="", found=None):
    """Every non-empty secret string stored anywhere in the config."""
    found = set() if found is None else found
    if isinstance(value, dict):
        for k, v in value.items():
            _secrets(v, k, found)
    elif isinstance(value, list):
        for v in value:
            _secrets(v, name, found)
    elif isinstance(value, str) and value and _is_secret(name):
        found.add(value)
    return found


def mask(value, name="", known=None):
    """Copy of a value with every secret replaced by '***'.

    Also hides a secret pasted into a non-secret field (like model)."""
    if known is None:
        known = _secrets(value, name)
    if isinstance(value, dict):
        return dict((k, mask(v, k, known)) for k, v in value.items())
    if isinstance(value, list):
        return [mask(v, name, known) for v in value]
    if isinstance(value, str) and value and (_is_secret(name) or value in known):
        return "***"
    return value


def redacted():
    """Whole config, safe to print or send to a chat."""
    return mask(raw())


def provider_summary():
    """Name, type, model of every configured provider (no secrets)."""
    cfg = raw()
    rows = []
    o = cfg.get("openrouter") or {}
    if o.get("api_key") and o.get("model"):
        rows.append(("openrouter-main", "openrouter", str(o["model"])))
    for p in cfg.get("providers") or []:
        if isinstance(p, dict):
            model = str(p.get("model", ""))
            if model and model == str(p.get("api_key", "")):
                model = "***"  # a key pasted into the model field
            rows.append((str(p.get("name", "?")), str(p.get("type", "?")), model))
    return rows


def check():
    """List of human-readable problems found in the config. Changes nothing."""
    cfg = raw()
    problems = []
    for p in cfg.get("providers") or []:
        if not isinstance(p, dict):
            problems.append("a provider entry is not an object")
            continue
        name = p.get("name", "?")
        key, model = str(p.get("api_key", "")), str(p.get("model", ""))
        if not model:
            problems.append("provider %s has no model" % name)
        elif key and model == key:
            problems.append("provider %s: model value equals its API key "
                            "(probably pasted into the wrong field)" % name)
        if not key:
            problems.append("provider %s has no API key" % name)
    if cfg.get("language") not in ("en", "bn"):
        problems.append("language is not en or bn")
    return problems
