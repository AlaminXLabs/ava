"""The user's own X account through the official API (OAuth 1.0a)."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

from .cronlib import HOME

FILE = HOME / "whatsapp" / "x.json"
API = "https://api.x.com/2/"
NAMES = ("api_key", "api_secret", "token", "token_secret")


def keys():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}


def save(values):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(dict(zip(NAMES, values))))
    os.chmod(FILE, 0o600)


def _q(text):
    return urllib.parse.quote(str(text), safe="~")


def sign(method, url, params, k, nonce, stamp):
    """-> the Authorization header for one request."""
    oauth = {"oauth_consumer_key": k["api_key"], "oauth_nonce": nonce,
             "oauth_signature_method": "HMAC-SHA1", "oauth_timestamp": str(stamp),
             "oauth_token": k["token"], "oauth_version": "1.0"}
    every = sorted((_q(a), _q(b)) for a, b in list(oauth.items()) + list(params.items()))
    base = "&".join([method, _q(url), _q("&".join("%s=%s" % p for p in every))])
    key = _q(k["api_secret"]) + "&" + _q(k["token_secret"])
    oauth["oauth_signature"] = base64.b64encode(
        hmac.new(key.encode(), base.encode(), hashlib.sha1).digest()).decode()
    return "OAuth " + ", ".join('%s="%s"' % (_q(a), _q(b)) for a, b in sorted(oauth.items()))


def call(method, path, params=None, body=None):
    k, url = keys(), API + path
    if not k:
        raise ValueError("X কী যোগ করা নেই")
    params = params or {}
    header = sign(method, url, params, k, secrets.token_hex(16), int(time.time()))
    if params:
        url += "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    req = urllib.request.Request(
        url, data=json.dumps(body).encode() if body else None, method=method,
        headers={"Authorization": header, "Content-Type": "application/json",
                 "User-Agent": "AVA"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        hint = {401: "কী ভুল", 402: "ক্রেডিট নেই", 403: "অনুমতি নেই (Read and write লাগবে)",
                429: "লিমিট শেষ"}.get(e.code, "")
        raise ValueError("X HTTP %s %s %s" % (e.code, hint, e.read().decode(errors="replace")[:200]))


def me():
    d = call("GET", "users/me", {"user.fields": "public_metrics,description"})["data"]
    m = d.get("public_metrics", {})
    return "@%s (%s)\nফলোয়ার: %s | ফলোয়িং: %s | পোস্ট: %s\n%s" % (
        d.get("username"), d.get("name"), m.get("followers_count"),
        m.get("following_count"), m.get("tweet_count"), d.get("description", ""))


def posts():
    uid = call("GET", "users/me")["data"]["id"]
    rows = call("GET", "users/%s/tweets" % uid, {"max_results": 10}).get("data", [])
    return "\n\n".join("ID %s\n%s" % (r["id"], r["text"]) for r in rows) or "কোনো পোস্ট নেই।"


def post(text):
    d = call("POST", "tweets", body={"text": text})["data"]
    return "✅ পোস্ট হয়েছে: https://x.com/i/status/%s" % d["id"]


def delete(post_id):
    if not str(post_id).isdigit():
        raise ValueError("পোস্টের ID দিন")
    done = call("DELETE", "tweets/%s" % post_id)["data"].get("deleted")
    return "🗑️ পোস্ট মোছা হয়েছে।" if done else "মোছা যায়নি।"
