import json
import re
import urllib.error
import urllib.parse
import urllib.request

from .. import config
from .. import discord_api as D

NAME = "api"
TOOLSET = "api"
DESCRIPTION = (
    "Call any web API with the tokens the user added; the token is added "
    "by code and never shown. You can do anything the token's own "
    "permissions allow (the service itself says no otherwise). "
    'args: {"action": "services"|"scopes"|"call", "service": "github", '
    '"method": "GET", "path": "/user/repos", "query": {}, "body": {}}. '
    "services lists the connected services. scopes shows who the token is "
    "and what it may do. call sends one request (path starts with /). "
    "Built in: github, discord, telegram (path = bot method, "
    "e.g. /sendMessage). Others the user added with ava-service. "
    "If unsure about an endpoint, read the service's API docs first."
)
MAXOUT = 6000
WHOAMI = {"github": "/user", "discord": "/users/@me",
          "telegram": "/getMe"}
SHOW = ("x-oauth-scopes", "x-accepted-oauth-scopes", "location",
        "x-ratelimit-remaining", "retry-after")
DANGER_PATH = (r"/transfer$", r"/bans?(/|$)", r"/actions/secrets",
               r"/(members|collaborators)/[^/]+$")
TG_DANGER = ("logOut", "close", "leaveChat", "banChatMember")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _services():
    cfg = config.load()
    s = {}
    gh = (cfg.get("github") or {}).get("token")
    if gh:
        s["github"] = {
            "base": "https://api.github.com", "token": gh,
            "auth": "Bearer",
            "headers": {"Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28"}}
    tg = (cfg.get("telegram") or {}).get("token")
    if tg:
        s["telegram"] = {"base": "https://api.telegram.org/bot" + tg,
                         "token": tg, "auth": None}
    try:
        dc = D.load().get("token")
    except Exception:
        dc = ""
    if dc:
        s["discord"] = {"base": D.API, "token": dc, "auth": "Bot"}
    for name, v in (cfg.get("services") or {}).items():
        if isinstance(v, dict) and v.get("base") and v.get("token"):
            s[name] = {"base": v["base"].rstrip("/"), "token": v["token"],
                       "auth": v.get("auth", "Bearer"),
                       "header": v.get("header", "Authorization")}
    return s


def _s(args, key):
    return str(args.get(key, "")).strip()


def _secrets():
    return [v["token"] for v in _services().values() if v.get("token")]


def _redact(text):
    for t in _secrets():
        text = text.replace(t, "***")
    return text


def _method(args):
    return (_s(args, "method") or "GET").upper()


def _body_text(args):
    return json.dumps(args.get("body"), default=str) + _s(args, "path")


def check(args):
    a = _s(args, "action")
    if a in ("services", "scopes"):
        return "safe", "shows connected services"
    if a != "call":
        return "deny", "unknown api action"
    m, path = _method(args), _s(args, "path")
    svc = _s(args, "service")
    if m not in ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"):
        return "deny", "unsupported HTTP method"
    if not path.startswith("/") or "://" in path or len(path) > 500:
        return "deny", "path must start with / and stay on the service"
    if re.search(r"[\s\x00-\x1f]", path):
        return "deny", "bad characters in path"
    if any(t and t in _body_text(args) for t in _secrets()):
        return "deny", "request contains a stored token"
    if svc == "telegram":
        name = path.lstrip("/").split("?")[0]
        if name in TG_DANGER:
            return "danger", "dangerous Telegram bot action"
        if name.startswith("get"):
            return "safe", "reads from Telegram"
        return "ask", "changes something through the Telegram bot"
    if m in ("GET", "HEAD"):
        return "safe", "reads from " + svc
    if m == "DELETE":
        return "danger", "DELETE can permanently remove things"
    body = args.get("body") if isinstance(args.get("body"), dict) else {}
    if body.get("private") is False:
        return "danger", "makes something public"
    if any(re.search(p, path) for p in DANGER_PATH):
        return "danger", "sensitive change (access, secrets, ownership)"
    return "ask", "changes something on " + svc


def summarize(args):
    if _s(args, "action") != "call":
        return _s(args, "action") + " " + _s(args, "service")
    return ("%s %s %s" % (_method(args), _s(args, "service"),
                          _s(args, "path")))[:200]


def _send(svc, method, path, query, body):
    url = svc["base"] + path
    if isinstance(query, dict) and query:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(query)
    data = None
    headers = {"User-Agent": "AVA", "Accept": "application/json"}
    headers.update(svc.get("headers") or {})
    if body is not None and method != "GET":
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    auth = svc.get("auth")
    if auth == "raw":
        headers[svc.get("header", "Authorization")] = svc["token"]
    elif auth:
        headers[svc.get("header", "Authorization")] = (
            auth + " " + svc["token"])
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method=method)
    op = urllib.request.build_opener(_NoRedirect)
    try:
        r = op.open(req, timeout=40)
        status, hdr, raw = r.status, r.headers, r.read(2000000)
    except urllib.error.HTTPError as e:
        status, hdr, raw = e.code, e.headers, e.read(2000000)
    return status, hdr, raw.decode("utf-8", "replace")


def _format(status, hdr, text):
    lines = ["HTTP %d" % status]
    for k in SHOW:
        if hdr.get(k):
            lines.append("%s: %s" % (k, hdr.get(k)))
    text = _redact(text)
    if len(text) > MAXOUT:
        text = text[:MAXOUT] + "\n... (cut, %d more chars; use query "\
            "filters or a narrower path)" % (len(text) - MAXOUT)
    return "\n".join(lines) + "\n" + text


def run(args, cwd=None):
    a = _s(args, "action")
    svcs = _services()
    if a == "services":
        return "\n".join("%s -> %s" % (n, _redact(v["base"]))
                         for n, v in sorted(svcs.items())) or \
            "(no services connected)"
    name = _s(args, "service")
    svc = svcs.get(name)
    if svc is None:
        return "ERROR: service '%s' not connected. Connected: %s" % (
            name, ", ".join(sorted(svcs)) or "none")
    try:
        if a == "scopes":
            if name not in WHOAMI:
                return "ERROR: use action call with a known endpoint"
            st, hdr, text = _send(svc, "GET", WHOAMI[name], None, None)
            return _format(st, hdr, text)
        st, hdr, text = _send(svc, _method(args), _s(args, "path"),
                              args.get("query"), args.get("body"))
        return _format(st, hdr, text)
    except Exception as e:
        return "ERROR: " + _redact("%s: %s" % (type(e).__name__, e))
