import json
import urllib.error
import urllib.request


class ApiError(Exception):
    def __init__(self, message, status=0, retry_after=0):
        Exception.__init__(self, message)
        self.status = status
        self.retry_after = retry_after


def _request(base_url, api_key, method, path, payload=None, timeout=90):
    headers = {"Content-Type": "application/json", "User-Agent": "ava"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        base_url.rstrip("/") + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            j = json.loads(body)
            msg = j.get("error", j)
            if isinstance(msg, dict):
                msg = msg.get("message", body)
        except (ValueError, AttributeError):
            msg = body
        try:
            ra = int(float(e.headers.get("Retry-After", 0)))
        except (TypeError, ValueError):
            ra = 0
        raise ApiError("HTTP %s: %s" % (e.code, str(msg)[:300]), e.code, ra)
    except urllib.error.URLError as e:
        raise ApiError("Network error: %s" % e.reason)
    except (OSError, ValueError) as e:
        raise ApiError("Network error: %s" % type(e).__name__)


def list_models(base_url, api_key):
    data = _request(base_url, api_key, "GET", "/models", timeout=30)
    items = data.get("data", []) if isinstance(data, dict) else data
    ids = []
    for m in items:
        mid = m.get("id") if isinstance(m, dict) else None
        if mid:
            ids.append(mid[7:] if mid.startswith("models/") else mid)
    return sorted(ids)


def chat(base_url, api_key, model, messages, timeout=90):
    data = _request(base_url, api_key, "POST", "/chat/completions",
                    {"model": model, "messages": messages}, timeout)
    try:
        return data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        raise ApiError("Bad response: " + json.dumps(data)[:300])
