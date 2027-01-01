"""Keep several GitHub tokens, each with a name and what it is for.

Run:  cd ~/ava && python -m ava.ghvault
Tokens stay only on this phone (~/.ava/github_vault.json). AVA uses a token by
its name; it never sees the token itself. Nothing switches between accounts alone.
"""
import base64
import getpass
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

from . import config
from .cronlib import HOME

FILE = HOME / "github_vault.json"
API = "https://api.github.com"
LIMIT = 150


def load():
    try:
        data = json.loads(FILE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def store(data):
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    os.chmod(str(tmp), 0o600)
    tmp.replace(FILE)


def call(token, path, method="GET", body=None):
    request = urllib.request.Request(
        API + path, method=method, data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json", "User-Agent": "ava"})
    try:
        with urllib.request.urlopen(request, timeout=40) as reply:
            return json.loads(reply.read().decode() or "{}")
    except urllib.error.HTTPError as error:
        raise ValueError("GitHub said %d" % error.code)


def add(name, purpose, token):
    name, token = name.strip().lower(), token.strip().strip("\"'")
    if not re.fullmatch(r"[\w-]{1,30}", name) or not token:
        return "%s: name must be one word, and a token is needed" % (name or "?")
    data = load()
    if name not in data and len(data) >= LIMIT:
        return "%s: already %d entries" % (name, LIMIT)
    try:
        user = call(token, "/user").get("login", "?")
    except (ValueError, OSError) as error:
        return "%s: not saved (%s)" % (name, error)
    data[name] = {"user": user, "purpose": purpose.strip()[:200], "token": token}
    store(data)
    return "%s: saved (account %s)" % (name, user)


def listing():
    rows = ["%s | account %s | %s" % (n, e["user"], e["purpose"]) for n, e in sorted(load().items())]
    return "\n".join(rows) or "No token saved. Add with: python -m ava.ghvault"


def entry(name):
    found = load().get(str(name).strip().lower())
    if not found:
        raise ValueError("no entry '%s'. Saved entries:\n%s" % (name, listing()))
    return found


def repo_path(repo, path=""):
    repo, path = str(repo).strip(), str(path).strip().strip("/")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or ".." in repo or ".." in path.split("/"):
        raise ValueError("write the repo as owner/name, and a normal path")
    return "/repos/%s/contents/%s" % (repo, urllib.parse.quote(path))


def repos(name):
    found = call(entry(name)["token"], "/user/repos?per_page=100&sort=updated")
    return "\n".join("%s%s" % (r["full_name"], " (private)" if r["private"] else "") for r in found) or "no repos"


def read_file(name, repo, path):
    data = call(entry(name)["token"], repo_path(repo, path))
    if isinstance(data, list):
        return "\n".join("%s %s" % (x["type"], x["name"]) for x in data)
    return base64.b64decode(data.get("content", "")).decode("utf-8", "replace")[:6000]


def write_file(name, repo, path, content, message="update by AVA"):
    token, address = entry(name)["token"], repo_path(repo, path)
    if any(e["token"] in str(content) for e in load().values()):
        raise ValueError("the content has a saved token in it; not uploaded")
    body = {"message": str(message)[:200], "content": base64.b64encode(str(content).encode()).decode()}
    try:
        body["sha"] = call(token, address)["sha"]
    except ValueError as error:
        if "404" not in str(error):
            raise
    call(token, address, "PUT", body)
    return "uploaded %s to %s" % (path, repo)


def use(name):
    found = entry(name)
    cfg = config.load()
    cfg["github"]["token"], cfg["github"]["user"] = found["token"], found["user"]
    config.save(cfg)
    return "AVA's main GitHub account is now %s (%s)" % (name, found["user"])


def bulk(path):
    """Lines of  name | purpose | token . The file is deleted after a full success."""
    path = os.path.expanduser(path)
    with open(path, encoding="utf-8") as f:
        lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]
    failed = 0
    for line in lines:
        parts = [p.strip() for p in line.split("|")]
        result = add(*parts) if len(parts) == 3 else "one line is not name | purpose | token"
        failed += ": saved" not in result
        print(result)
    if not failed:
        os.remove(path)
        print("All saved. The file with the tokens was deleted.")
    else:
        print("%d not saved. Fix them, then delete %s yourself (it holds tokens)." % (failed, path))


def main():
    while True:
        print("\n1) Add one  2) Add many from a file  3) List  4) Remove  5) Make main  6) Exit")
        choice = input("Choose: ").strip()
        try:
            if choice == "1":
                name = input("Short name (one word): ")
                purpose = input("What is it for: ")
                print(add(name, purpose, getpass.getpass("Token (hidden): ")))
            elif choice == "2":
                bulk(input("File path [~/tokens.txt]: ").strip() or "~/tokens.txt")
            elif choice == "3":
                print(listing())
            elif choice == "4":
                data = load()
                found = data.pop(input("Name: ").strip().lower(), None)
                store(data)
                print("Removed." if found else "No such name.")
            elif choice == "5":
                print(use(input("Name: ")))
            else:
                return 0
        except (OSError, ValueError) as error:
            print("Failed:", error)


if __name__ == "__main__":
    sys.exit(main())
