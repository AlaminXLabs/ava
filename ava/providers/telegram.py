import json
import urllib.error
import urllib.request


class TelegramError(Exception):
    pass


def call(token, method, params=None, timeout=40):
    url = "https://api.telegram.org/bot%s/%s" % (token, method)
    data = json.dumps(params or {}).encode()
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            res = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            desc = json.loads(e.read().decode()).get("description", "")
        except ValueError:
            desc = ""
        raise TelegramError("HTTP %s: %s" % (e.code, desc))
    except urllib.error.URLError as e:
        raise TelegramError("Network error: %s" % e.reason)
    except OSError as e:
        raise TelegramError("Network error: %s" % type(e).__name__)
    except ValueError:
        raise TelegramError("Bad response from Telegram")
    if not res.get("ok"):
        raise TelegramError(res.get("description", "unknown error"))
    return res.get("result")


def get_updates(token, offset, timeout=30):
    return call(token, "getUpdates", {
        "offset": offset,
        "timeout": timeout,
        "allowed_updates": ["message"],
    }, timeout=timeout + 15)


def send_message(token, chat_id, text):
    text = text or "(empty)"
    for i in range(0, len(text), 4000):
        call(token, "sendMessage", {"chat_id": chat_id, "text": text[i:i + 4000]})
