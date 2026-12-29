"""The user's own Google account (OAuth for a desktop app made in Google Cloud Console)."""
import base64
import getpass
import hashlib
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from email.mime.text import MIMEText
from http.server import BaseHTTPRequestHandler, HTTPServer

from .cronlib import HOME

FILE = HOME / "google.json"
AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
PORT = 8791
REDIRECT = "http://127.0.0.1:%d" % PORT
SCOPES = " ".join(["openid", "email"] + ["https://www.googleapis.com/auth/" + s for s in (
    "gmail.readonly", "gmail.send", "drive.file", "calendar.events", "webmasters.readonly")])


def load():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}


def save(data):
    HOME.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(data))
    os.chmod(str(FILE), 0o600)


def _http(url, data=None, headers=None, method=None, raw=False):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            body = r.read(2_000_000).decode(errors="replace")
    except urllib.error.HTTPError as e:
        raise ValueError("Google HTTP %s %s" % (e.code, e.read().decode(errors="replace")[:300]))
    return body if raw else json.loads(body or "{}")


def _token_request(fields):
    return _http(TOKEN, urllib.parse.urlencode(fields).encode(),
                 {"Content-Type": "application/x-www-form-urlencoded"})


def _access():
    data = load()
    if not data.get("refresh_token"):
        raise ValueError("Google is not connected. Run: ava setup")
    if data.get("expires", 0) < time.time() + 60:
        got = _token_request({"client_id": data["client_id"], "client_secret": data["client_secret"],
                              "refresh_token": data["refresh_token"], "grant_type": "refresh_token"})
        data.update(access_token=got["access_token"], expires=time.time() + got.get("expires_in", 3000))
        save(data)
    return data["access_token"]


def api(url, body=None, method=None, content_type="application/json", raw=False):
    headers = {"Authorization": "Bearer " + _access()}
    if body is not None:
        headers["Content-Type"] = content_type
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
    return _http(url, body, headers, method, raw)


class _Back(BaseHTTPRequestHandler):
    got = {}

    def do_GET(self):
        _Back.got = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write("AVA: হয়ে গেছে, Termux-এ ফিরে যান। Done, go back to Termux.".encode())

    def log_message(self, *args):
        pass


def setup(lang="bn"):
    bn = lang == "bn"
    print("\n== Google ==\n" + (
        "১) console.cloud.google.com এ প্রজেক্ট বানান।\n"
        "২) APIs & Services > Library থেকে Gmail, Drive, Calendar, Search Console API চালু করুন।\n"
        "৩) OAuth consent screen এ নিজের ইমেইল Test user হিসেবে যোগ করুন।\n"
        "৪) Credentials > Create credentials > OAuth client ID > Desktop app।" if bn else
        "1) Create a project at console.cloud.google.com.\n"
        "2) APIs & Services > Library: enable Gmail, Drive, Calendar and Search Console APIs.\n"
        "3) OAuth consent screen: add your own email as a Test user.\n"
        "4) Credentials > Create credentials > OAuth client ID > Desktop app."))
    client = input("Client ID (Enter = %s): " % ("বাদ" if bn else "skip")).strip()
    secret = getpass.getpass("Client secret: ").strip() if client else ""
    if not client or not secret:
        return
    verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(16)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    url = AUTH + "?" + urllib.parse.urlencode({
        "client_id": client, "redirect_uri": REDIRECT, "response_type": "code", "scope": SCOPES,
        "access_type": "offline", "prompt": "consent", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    server = HTTPServer(("127.0.0.1", PORT), _Back)
    server.timeout = 300
    print(("\nএই লিংক ব্রাউজারে খুলে অনুমতি দিন:\n" if bn else "\nOpen this link and allow access:\n") + url)
    _Back.got = {}
    try:
        server.handle_request()
    finally:
        server.server_close()
    got = _Back.got
    if got.get("state") != state or not got.get("code"):
        print("অনুমতি পাওয়া যায়নি।" if bn else "No permission received.")
        return
    tokens = _token_request({"client_id": client, "client_secret": secret, "code": got["code"],
                             "code_verifier": verifier, "redirect_uri": REDIRECT,
                             "grant_type": "authorization_code"})
    save({"client_id": client, "client_secret": secret, "refresh_token": tokens.get("refresh_token"),
          "access_token": tokens.get("access_token"), "expires": time.time() + tokens.get("expires_in", 3000)})
    print("Google যুক্ত হলো।" if bn else "Google connected.")


def _q(value):
    return urllib.parse.quote(str(value), safe="")


GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me/"


def mail_list(search=""):
    rows = api(GMAIL + "messages?maxResults=8&q=" + _q(search)).get("messages", [])
    out = []
    for row in rows:
        m = api(GMAIL + "messages/%s?format=metadata&metadataHeaders=From&metadataHeaders=Subject" % _q(row["id"]))
        head = {h["name"]: h["value"] for h in m.get("payload", {}).get("headers", [])}
        out.append("ID %s\n%s\n%s\n%s" % (row["id"], head.get("From", ""), head.get("Subject", ""),
                                          m.get("snippet", "")))
    return "\n\n".join(out) or "(no mail)"


def mail_read(message_id):
    def text(part):
        data = part.get("body", {}).get("data")
        if part.get("mimeType") == "text/plain" and data:
            return base64.urlsafe_b64decode(data + "===").decode(errors="replace")
        return "".join(text(p) for p in part.get("parts", []))
    m = api(GMAIL + "messages/%s?format=full" % _q(message_id))
    return (text(m.get("payload", {})) or m.get("snippet", ""))[:6000]


def mail_send(to, subject, body):
    msg = MIMEText(body, "plain", "utf-8")
    msg["To"], msg["Subject"] = to, subject
    api(GMAIL + "messages/send", {"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode()})
    return "sent to %s" % to


def drive_list():
    rows = api("https://www.googleapis.com/drive/v3/files?pageSize=20").get("files", [])
    return "\n".join("%s  %s" % (r["id"], r["name"]) for r in rows) or "(no files made by AVA yet)"


def drive_upload(path):
    name = os.path.basename(path)
    with open(path, "rb") as f:
        content = f.read(20_000_000)
    edge = "ava" + secrets.token_hex(12)
    body = ("--%s\r\nContent-Type: application/json\r\n\r\n%s\r\n--%s\r\nContent-Type: application/octet-stream"
            "\r\n\r\n" % (edge, json.dumps({"name": name}), edge)).encode() + content + ("\r\n--%s--" % edge).encode()
    got = api("https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart", body, "POST",
              "multipart/related; boundary=" + edge)
    return "uploaded %s (id %s)" % (name, got.get("id"))


CAL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"


def calendar_list():
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    rows = api(CAL + "?singleEvents=true&orderBy=startTime&maxResults=10&timeMin=" + now).get("items", [])
    return "\n".join("%s  %s" % (r.get("start", {}).get("dateTime") or r.get("start", {}).get("date"),
                                 r.get("summary", "")) for r in rows) or "(no coming events)"


def calendar_add(title, start, end):
    """start/end like 2026-12-29T10:00:00+06:00"""
    got = api(CAL, {"summary": title, "start": {"dateTime": start}, "end": {"dateTime": end}})
    return "added: " + got.get("htmlLink", title)


def sites():
    rows = api("https://www.googleapis.com/webmasters/v3/sites").get("siteEntry", [])
    return "\n".join(r["siteUrl"] for r in rows) or "(no sites in Search Console)"


def search_report(site):
    end = time.strftime("%Y-%m-%d")
    start = time.strftime("%Y-%m-%d", time.localtime(time.time() - 28 * 86400))
    rows = api("https://www.googleapis.com/webmasters/v3/sites/%s/searchAnalytics/query" % _q(site),
               {"startDate": start, "endDate": end, "dimensions": ["query"], "rowLimit": 15}).get("rows", [])
    return "\n".join("%s | clicks %d | views %d" % (r["keys"][0], r["clicks"], r["impressions"])
                     for r in rows) or "(no data)"
