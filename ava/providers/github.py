import base64
import http.client
import json
import socket
import ssl
import time
import urllib.error
import urllib.request
from urllib.parse import quote

API = "https://api.github.com"
RETRY_CODES = (429, 500, 502, 503, 504)
NETWORK_ERRORS = (http.client.HTTPException, ConnectionError, TimeoutError,
                  socket.timeout, ssl.SSLError)


class GitHubError(Exception):
    pass


def _request(token, method, path, payload=None, timeout=30, tries=5):
    headers = {
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ava-agent",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    last = "unknown error"
    for attempt in range(tries):
        req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read().decode()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            try:
                msg = json.loads(body).get("message", body)
            except ValueError:
                msg = body
            last = "HTTP %s: %s" % (e.code, str(msg)[:300])
            if e.code in RETRY_CODES and attempt < tries - 1:
                try:
                    wait = min(int(e.headers.get("Retry-After", 0)), 30)
                except (TypeError, ValueError):
                    wait = 0
                time.sleep(max(wait, 2 * (attempt + 1)))
                continue
            raise GitHubError(last)
        except urllib.error.URLError as e:
            last = "Network error: %s" % e.reason
        except NETWORK_ERRORS as e:
            last = "Network error: %s" % type(e).__name__
        if attempt < tries - 1:
            time.sleep(2 * (attempt + 1))
    raise GitHubError(last + " (gave up after %d tries)" % tries)


def whoami(token):
    return _request(token, "GET", "/user")


def list_repos(token, limit=30):
    return _request(token, "GET", "/user/repos?per_page=%d&sort=updated" % limit)


def list_issues(token, repo, limit=20):
    return _request(token, "GET", "/repos/%s/issues?per_page=%d&state=open" % (repo, limit))


def create_repo(token, name, private=True, description=""):
    return _request(token, "POST", "/user/repos", {
        "name": name,
        "private": private,
        "description": description,
        "auto_init": True,
    })


def get_file(token, repo, path):
    return _request(token, "GET", "/repos/%s/contents/%s" % (repo, quote(path)))


def put_file(token, repo, path, content, message):
    """Upload a file. A file whose content is already identical on GitHub is skipped."""
    sha = None
    try:
        existing = get_file(token, repo, path)
        if isinstance(existing, dict):
            sha = existing.get("sha")
            if existing.get("encoding") == "base64":
                old = base64.b64decode(existing.get("content", "")).decode(errors="replace")
                if old == content:
                    return {"content": {"html_url": existing.get("html_url")}, "unchanged": True}
    except GitHubError as e:
        if "HTTP 404" not in str(e):
            raise
    payload = {
        "message": message,
        "content": base64.b64encode(content.encode()).decode(),
    }
    if sha:
        payload["sha"] = sha
    return _request(token, "PUT", "/repos/%s/contents/%s" % (repo, quote(path)), payload)


def create_issue(token, repo, title, body=""):
    return _request(token, "POST", "/repos/%s/issues" % repo, {"title": title, "body": body})


def get_text(token, repo, path):
    data = get_file(token, repo, path)
    if isinstance(data, list):
        raise GitHubError("this path is a folder, not a file")
    return base64.b64decode(data.get("content", "")).decode(errors="replace")


def delete_file(token, repo, path, message):
    data = get_file(token, repo, path)
    if isinstance(data, list):
        raise GitHubError("this path is a folder; delete files one by one")
    return _request(token, "DELETE", "/repos/%s/contents/%s" % (repo, quote(path)),
                    {"message": message, "sha": data.get("sha")})


def delete_repo(token, repo):
    return _request(token, "DELETE", "/repos/%s" % repo)


def update_repo(token, repo, changes):
    return _request(token, "PATCH", "/repos/%s" % repo, changes)
