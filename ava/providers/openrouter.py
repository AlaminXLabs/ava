import json
import urllib.error
import urllib.request

BASE = "https://openrouter.ai/api/v1"


class ProviderError(Exception):
    pass


def _request(path, api_key=None, payload=None, timeout=120):
    headers = {
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/ava",
        "X-Title": "AVA",
    }
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:500]
        raise ProviderError("HTTP %s: %s" % (e.code, body))
    except urllib.error.URLError as e:
        raise ProviderError("Network error: %s" % e.reason)


def free_models():
    data = _request("/models")
    out = []
    for m in data.get("data", []):
        p = m.get("pricing", {})
        if str(p.get("prompt")) == "0" and str(p.get("completion")) == "0":
            out.append(m["id"])
    return sorted(out)


def chat(api_key, model, messages, timeout=120):
    data = _request(
        "/chat/completions",
        api_key,
        {"model": model, "messages": messages},
        timeout,
    )
    try:
        return data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        raise ProviderError("Bad response: " + json.dumps(data)[:500])


def check_key(api_key):
    data = _request("/auth/key", api_key)
    return data.get("data", {})
