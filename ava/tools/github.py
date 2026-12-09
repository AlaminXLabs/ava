import base64
import re

from .. import config
from ..providers import github as gh

NAME = "github"
DESCRIPTION = (
    'Use GitHub (the token is handled securely, never shown). '
    'args: {"action": "<name>", ...}. Actions: whoami; list_repos; '
    'list_issues {repo}; read_file {repo, path}; '
    'create_repo {name, private (default true), description}; '
    'put_file {repo, path, content, message}; '
    'create_issue {repo, title, body}; '
    'edit_file {repo, path, old, new, message} (replace text old with new in a file; old must appear exactly once); '
    'delete_file {repo, path, message}; '
    'delete_repo {repo, confirm_name} (confirm_name must equal the repo name; permanent); '
    'update_repo {repo, new_name, description, private}; '
    'publish_project {name} (upload this agent source and setup files to a PUBLIC repo, default name ava). '
    'repo is "owner/name", or just "name" for your own repos.'
)
READ = {"whoami", "list_repos", "list_issues", "read_file"}
WRITE = {"create_repo", "put_file", "create_issue", "publish_project",
         "edit_file", "update_repo"}

REPO_RE = re.compile(r"^[\w.-]+/[\w.-]+$")
NAME_RE = re.compile(r"^[\w.-]+$")


def _s(args, key):
    return str(args.get(key, "")).strip()


def _private(args):
    return str(args.get("private", True)).strip().lower() not in ("false", "0", "no")


def _repo(cfg, args):
    r = _s(args, "repo")
    if r and "/" not in r:
        r = cfg["github"]["user"] + "/" + r
    return r if REPO_RE.match(r) else ""


def _safe_path(p):
    return bool(p) and not p.startswith("/") and ".." not in p.split("/")


def _leaks(cfg, args):
    secrets = [cfg["github"]["token"], cfg["openrouter"]["api_key"]]
    text = " ".join(str(v) for v in args.values())
    return any(s and s in text for s in secrets)


def check(args):
    action = _s(args, "action")
    if action in READ:
        return "safe", "read-only GitHub action"
    if action == "delete_repo":
        return "danger", "PERMANENTLY DELETES a GitHub repository"
    if action == "delete_file":
        return "danger", "deletes a file from GitHub"
    if action == "publish_project":
        return "danger", "uploads source code to a PUBLIC GitHub repository"
    if action == "create_repo" and not _private(args):
        return "danger", "creates a PUBLIC repository"
    if action in WRITE:
        return "ask", "writes to GitHub"
    return "deny", "unknown GitHub action"


def summarize(args):
    action = _s(args, "action")
    parts = [action]
    for k in ("repo", "name", "path", "title"):
        if _s(args, k):
            parts.append("%s=%s" % (k, _s(args, k)))
    if action == "put_file":
        parts.append("(%d chars)" % len(str(args.get("content", ""))))
    if action == "create_repo":
        parts.append("private=%s" % _private(args))
    return " ".join(parts)


def run(args, cwd=None):
    cfg = config.load()
    token = cfg["github"]["token"]
    if not token:
        return "ERROR: no GitHub token set. Tell the user to run: ava github"
    if _leaks(cfg, args):
        return "DENIED: arguments contain a secret key"
    action = _s(args, "action")
    try:
        if action == "whoami":
            u = gh.whoami(token)
            return "login=%s name=%s public_repos=%s" % (
                u.get("login"), u.get("name"), u.get("public_repos"))
        if action == "list_repos":
            rows = gh.list_repos(token)
            lines = ["%s%s" % (r["full_name"], " (private)" if r.get("private") else "")
                     for r in rows]
            return "\n".join(lines) or "(no repos)"
        if action == "create_repo":
            name = _s(args, "name")
            if not NAME_RE.match(name):
                return "ERROR: invalid repo name"
            r = gh.create_repo(token, name, _private(args), _s(args, "description"))
            return "created: " + str(r.get("html_url"))

        if action == "publish_project":
            from .. import publish
            pname = _s(args, "name") or "ava"
            if not NAME_RE.match(pname):
                return "ERROR: invalid repo name"
            return publish.publish(cfg, pname)

        repo = _repo(cfg, args)
        if not repo:
            return "ERROR: repo must be owner/name"
        if action == "list_issues":
            rows = [i for i in gh.list_issues(token, repo) if "pull_request" not in i]
            return "\n".join("#%s %s" % (i["number"], i["title"]) for i in rows) or "(no open issues)"
        if action == "read_file":
            path = _s(args, "path")
            if not _safe_path(path):
                return "ERROR: invalid path"
            data = gh.get_file(token, repo, path)
            if isinstance(data, list):
                return "\n".join(d["name"] for d in data)
            text = base64.b64decode(data.get("content", "")).decode(errors="replace")
            return text[:4000]
        if action == "put_file":
            path = _s(args, "path")
            if not _safe_path(path):
                return "ERROR: invalid path"
            msg = _s(args, "message") or "Update via AVA"
            r = gh.put_file(token, repo, path, str(args.get("content", "")), msg)
            return "committed: " + str(r.get("content", {}).get("html_url"))
        if action == "edit_file":
            path = _s(args, "path")
            old = str(args.get("old", ""))
            if not _safe_path(path) or not old:
                return "ERROR: need valid path and non-empty old text"
            text = gh.get_text(token, repo, path)
            if text.count(old) != 1:
                return "ERROR: old text found %d times (must be exactly 1)" % text.count(old)
            msg = _s(args, "message") or "Edit via AVA"
            r = gh.put_file(token, repo, path, text.replace(old, str(args.get("new", ""))), msg)
            return "edited: " + str(r.get("content", {}).get("html_url"))
        if action == "delete_file":
            path = _s(args, "path")
            if not _safe_path(path):
                return "ERROR: invalid path"
            gh.delete_file(token, repo, path, _s(args, "message") or "Delete via AVA")
            return "deleted file: %s/%s" % (repo, path)
        if action == "delete_repo":
            if _s(args, "confirm_name") != repo.split("/")[1]:
                return "ERROR: confirm_name must equal the repo name exactly"
            gh.delete_repo(token, repo)
            return "deleted repo: " + repo
        if action == "update_repo":
            ch = {}
            if _s(args, "new_name"):
                if not NAME_RE.match(_s(args, "new_name")):
                    return "ERROR: invalid new_name"
                ch["name"] = _s(args, "new_name")
            if "description" in args:
                ch["description"] = _s(args, "description")
            if "private" in args:
                ch["private"] = _private(args)
            if not ch:
                return "ERROR: nothing to change"
            r = gh.update_repo(token, repo, ch)
            return "updated: " + str(r.get("html_url"))
        if action == "create_issue":
            title = _s(args, "title")
            if not title:
                return "ERROR: title required"
            r = gh.create_issue(token, repo, title, str(args.get("body", "")))
            return "issue created: " + str(r.get("html_url"))
        return "ERROR: unknown action"
    except gh.GitHubError as e:
        return "ERROR: %s" % e
