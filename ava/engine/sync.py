"""Keeps the index in your own private GitHub repository (only changed files are uploaded)."""
import hashlib
import json
import threading
import time

from .. import config, localsearch
from ..providers import github as gh

REPO = "ava-knowledge"
STATE = localsearch.HOME / "search_sync.json"
PIECE = 600000
_lock = threading.Lock()


def state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {"on": True, "pages": 0, "at": 0, "files": {}}


def _save(data):
    localsearch.HOME.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(data))


def _account():
    token = (config.load().get("github") or {}).get("token")
    if not token:
        raise ValueError("GitHub token is not set. Run: ava github")
    return token, "%s/%s" % (gh.whoami(token)["login"], REPO)


def _repo(token, repo, create):
    try:
        info = gh._request(token, "GET", "/repos/" + repo)
    except gh.GitHubError as e:
        if "HTTP 404" not in str(e) or not create:
            raise
        gh.create_repo(token, REPO, True, "AVA search knowledge (private)")
        time.sleep(2)
        return
    if not info.get("private"):
        raise ValueError("%s is public; nothing uploaded. Make it private first." % repo)


def push():
    with _lock:
        token, repo = _account()
        _repo(token, repo, True)
        c = localsearch._db()
        rows = c.execute("select url,title,body,fetched from pages order by url").fetchall()
        c.close()
        groups = {}
        for url, title, body, fetched in rows:
            key = hashlib.sha256(url.encode("utf-8", "replace")).hexdigest()[:2]
            groups.setdefault(key, []).append(json.dumps(
                {"url": url, "title": title, "text": body[:20000], "fetched": fetched}, ensure_ascii=False) + "\n")
        files = {}
        for key, lines in groups.items():
            part, size, number = [], 0, 1
            for line in lines:
                if part and size + len(line.encode("utf-8")) > PIECE:
                    files["pages/%s-%d.jsonl" % (key, number)] = "".join(part)
                    part, size, number = [], 0, number + 1
                part.append(line)
                size += len(line.encode("utf-8"))
            files["pages/%s-%d.jsonl" % (key, number)] = "".join(part)
        data = state()
        sent, hashes = 0, {}
        for path, content in sorted(files.items()):
            hashes[path] = hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]
            if data["files"].get(path) != hashes[path]:
                gh.put_file(token, repo, path, content, "AVA search data")
                data["files"][path] = hashes[path]
                _save(data)
                sent += 1
        gh.put_file(token, repo, "manifest.json", json.dumps({"files": sorted(files), "pages": len(rows)}),
                    "AVA search manifest")
        data.update(pages=len(rows), at=time.time(), files=hashes)
        _save(data)
        return "%d pages saved to private repo %s (%d files changed)" % (len(rows), repo, sent)


def pull():
    with _lock:
        token, repo = _account()
        manifest = json.loads(gh.get_text(token, repo, "manifest.json"))
        count = 0
        for path in manifest.get("files", []):
            if not str(path).startswith("pages/") or ".." in path:
                continue
            for line in gh.get_text(token, repo, path).splitlines():
                try:
                    item = json.loads(line)
                    if str(item["url"]).startswith(("http://", "https://")):
                        count += localsearch.add_page(item["url"], item.get("title", ""), item.get("text", ""))
                except (ValueError, KeyError, TypeError):
                    continue
        return "%d pages restored from %s" % (count, repo)


def auto():
    """In the background: restore into an empty index, or upload after 20 new pages."""
    data = state()
    if not data.get("on") or not (config.load().get("github") or {}).get("token"):
        return
    c = localsearch._db()
    pages = c.execute("select count(*) from pages").fetchone()[0]
    c.close()
    if pages == 0:
        job = pull
    elif pages - data.get("pages", 0) >= 20 and time.time() - data.get("at", 0) > 1800:
        job = push
    else:
        return

    def work():
        try:
            print("ava search sync: " + job(), flush=True)
        except Exception as e:
            print("ava search sync failed: %s" % type(e).__name__, flush=True)

    threading.Thread(target=work, daemon=True).start()
