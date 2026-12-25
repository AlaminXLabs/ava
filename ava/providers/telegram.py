import http.client
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

LOG = Path(os.environ.get("AVA_HOME", str(Path.home() / ".ava"))) / "logs" / "telegram_errors.log"
RETRY_CODES = (429, 500, 502, 503, 504)


class TelegramError(Exception):
    def __init__(self, msg, status=0):
        Exception.__init__(self, msg)
        self.status = status


def _log(method, msg):
    """Keep a record of every failure, so the real reason is never hidden."""
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(str(LOG), "a") as f:
            f.write("%s %s: %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), method, msg))
    except OSError:
        pass


def call(token, method, params=None, timeout=40, tries=4):
    url = "https://api.telegram.org/bot%s/%s" % (token, method)
    data = json.dumps(params or {}).encode()
    last, status = "unknown error", 0
    for attempt in range(tries):
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                res = json.loads(r.read().decode())
            if not res.get("ok"):
                raise TelegramError(res.get("description", "unknown error"), res.get("error_code", 0))
            return res.get("result")
        except urllib.error.HTTPError as e:
            status = e.code
            try:
                body = json.loads(e.read().decode())
            except ValueError:
                body = {}
            desc = str(body.get("description", "")).replace(token, "***")
            last = "HTTP %s: %s" % (e.code, desc)
            if e.code in RETRY_CODES and attempt < tries - 1:
                wait = int(body.get("parameters", {}).get("retry_after", 0)) or 2 * (attempt + 1)
                time.sleep(min(wait, 30))
                continue
            _log(method, last)
            raise TelegramError(last, e.code)
        except urllib.error.URLError as e:
            last = "Network error: %s" % e.reason
        except (OSError, http.client.HTTPException) as e:
            last = "Network error: %s" % type(e).__name__
        except ValueError:
            last = "Bad response from Telegram"
        if attempt < tries - 1:
            time.sleep(2 * (attempt + 1))
    _log(method, last + " (gave up after %d tries)" % tries)
    raise TelegramError(last + " (gave up after %d tries)" % tries, status)


def get_updates(token, offset, timeout=30):
    return call(token, "getUpdates", {
        "offset": offset,
        "timeout": timeout,
        "allowed_updates": ["message"],
    }, timeout=timeout + 15, tries=2)


def send_message(token, chat_id, text):
    text = text or "(empty)"
    for i in range(0, len(text), 4000):
        call(token, "sendMessage", {"chat_id": chat_id, "text": text[i:i + 4000]})


# BUTTON_UPDATES: also receive button presses
def get_updates(token, offset, timeout=30):
    return call(token, "getUpdates", {
        "offset": offset,
        "timeout": timeout,
        "allowed_updates": ["message", "callback_query"],
    }, timeout=timeout + 15, tries=2)
