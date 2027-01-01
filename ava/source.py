"""AVA's own source on GitHub: only new and changed files, never a secret, never without a yes.

Works through the GitHub API, so there is no git pull or rebase that can get stuck, and history
is only ever added to (never forced).
"""
import base64
import hashlib
import json
import os
import re
import shutil
import time
import urllib.request

from .cronlib import HOME
from .providers import github as gh

TOP = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
CONFIG = HOME / "source.json"
PLAN = HOME / "source_plan.json"
DEFAULT = "AlaminXLabs/ava"
FORBIDDEN = ("alaminxlabs/social-app",)
REPO = re.compile(r"^(?:https?://github\.com/)?([A-Za-z0-9-]{1,39})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?$")
ROOT_FILES = ("README.md", "CHANGELOG.md", "PROGRESS.md", "pyproject.toml", "install.sh", ".gitignore", "LICENSE")
SUFFIX = (".py", ".mjs", ".md", ".txt", ".toml", ".sh")
LIMIT = 500000


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.chmod(str(path), 0o600)


def repo():
    return read_json(CONFIG, {}).get("repo") or DEFAULT


def set_repo(text):
    found = REPO.match(text.strip())
    if not found:
        return "রিপো এভাবে লিখুন: owner/name"
    full = "%s/%s" % found.groups()
    if full.lower() in FORBIDDEN:
        return "%s সোর্সের রিপো হিসেবে নিষেধ করা আছে।" % full
    write_json(CONFIG, dict(read_json(CONFIG, {}), repo=full))
    return "সোর্স রিপো: %s। এখানে আপলোডের আগে প্রতিবার আপনার অনুমতি নেব।" % full


def secret(data):
    from .accounts import SECRET
    from .publish import SECRET_RES
    text = data.decode("utf-8", "replace")
    return bool(SECRET.search(text) or any(r.search(text) for r in SECRET_RES))


def local_files():
    """-> ({path in the repo: bytes}, [paths left out because they look like they hold a secret])."""
    from .publish import is_skipped
    found = {}
    for base in ("ava", "tests"):
        for folder, dirs, files in os.walk(os.path.join(TOP, base)):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "node_modules", ".git")]
            for name in files:
                if name.endswith(SUFFIX) or name == "manifest.json" and folder.endswith("built_tools"):
                    if not is_skipped(name) and ".before" not in name and ".backup" not in name:
                        found[os.path.relpath(os.path.join(folder, name), TOP)] = os.path.join(folder, name)
    for name in ROOT_FILES:
        found[name] = os.path.join(TOP, name)
    found["bridge/bridge.mjs"] = str(HOME / "whatsapp" / "bridge.mjs")
    out, held = {}, []
    for rel, path in sorted(found.items()):
        try:
            if os.path.islink(path) or os.path.getsize(path) > LIMIT:
                continue
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            continue
        # tests contain made-up keys on purpose; a file with one stays on the phone
        if secret(data):
            held.append(rel)
        else:
            out[rel] = data
    return out, held


def blob_id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def token_for(full):
    """-> (account name, token): the chosen one, then the "ava github" token, then any that may write."""
    from . import accounts, config
    rows = accounts.load()
    chosen = read_json(CONFIG, {}).get("account")
    own = config.load().get("github") or {}
    if own.get("token"):
        rows = dict(rows, **{own.get("user") or "ava github": {"token": own["token"]}})
    for name in sorted(rows, key=lambda n: (n != chosen, n != (own.get("user") or "ava github"))):
        try:
            info = gh._request(rows[name]["token"], "GET", "/repos/" + full, tries=2)
        except gh.GitHubError:
            continue
        if info.get("permissions", {}).get("push"):
            return name, rows[name]["token"]
    return None, None


def remote(token, full):
    """-> (branch, head commit, its tree, {path: blob id})."""
    branch = gh._request(token, "GET", "/repos/" + full)["default_branch"]
    head = gh._request(token, "GET", "/repos/%s/git/ref/heads/%s" % (full, branch))["object"]["sha"]
    tree = gh._request(token, "GET", "/repos/%s/git/commits/%s" % (full, head))["tree"]["sha"]
    listing = gh._request(token, "GET", "/repos/%s/git/trees/%s?recursive=1" % (full, tree))
    if listing.get("truncated"):
        raise gh.GitHubError("the repository is too large to compare")
    return branch, head, tree, {r["path"]: r["sha"] for r in listing["tree"] if r["type"] == "blob"}


def others(paths):
    return [p for p in paths if not p.startswith(("ava/", "tests/", "updates/", "bridge/")) and p not in ROOT_FILES]


def compare(token, full):
    local, held = local_files()
    branch, head, tree, there = remote(token, full)
    changed = {p: d for p, d in local.items() if there.get(p) != blob_id(d)}
    return local, held, changed, (branch, head, tree, there)


def tests():
    from . import push_changes
    try:
        return push_changes.run_tests()
    except Exception as error:
        return "টেস্ট চালানো যায়নি: %s" % str(error)[:100]


def plan():
    full = repo()
    name, token = token_for(full)
    if not token:
        return ("%s রিপোতে লিখতে পারে এমন GitHub টোকেন নেই। Termux-এ আগের মতো ava github দিয়ে "
                "টোকেন দিন, তারপর আবার ava publish।" % full)
    try:
        _, held, changed, (_, _, _, there) = compare(token, full)
    except gh.GitHubError as error:
        return "রিপো পড়তে পারিনি: %s" % str(error).replace(token, "***")[:200]
    if not changed:
        PLAN.unlink(missing_ok=True)
        return "%s-এ সব ফাইল আগে থেকেই একই আছে।" % full
    write_json(PLAN, {"repo": full, "files": {p: blob_id(d) for p, d in changed.items()}})
    from . import aiedits
    mine = set(aiedits.all_files())
    lines = ["আপলোড হবে (%d টা ফাইল), রিপো %s, অ্যাকাউন্ট %s:" % (len(changed), full, name)]
    for path, data in sorted(changed.items()):
        lines.append("%s %s (%.1f KB)%s" % ("বদল" if path in there else "নতুন", path, len(data) / 1024.0,
                                           " - AVA লিখেছে" if path in mine else ""))
    if held:
        lines.append("গোপন কী-র মতো লেখা থাকায় বাদ: " + ", ".join(held[:10]))
    extra = others(there)
    if extra:
        lines.append("রিপোতে সোর্স ছাড়া অন্য ফাইলও আছে (আমি মুছব না): " + ", ".join(sorted(extra)[:8]))
    lines.append(tests())
    lines.append("পাঠাতে লিখুন: publish yes (অথবা: হ্যাঁ পাঠাও)")
    return "\n".join(lines)


def upload():
    saved = read_json(PLAN, {})
    full = repo()
    if saved.get("repo") != full:
        return "আগে লিখুন: সোর্স আপলোড করো (তালিকা দেখে তারপর হ্যাঁ বলবেন)।"
    name, token = token_for(full)
    if not token:
        return "লেখার অনুমতিওয়ালা অ্যাকাউন্ট পাইনি।"
    try:
        _, _, changed, (branch, head, tree, _) = compare(token, full)
        if {p: blob_id(d) for p, d in changed.items()} != saved.get("files"):
            return "তালিকা দেখার পর ফাইল বদলে গেছে। আবার লিখুন: সোর্স আপলোড করো"
        base = "/repos/%s/git/" % full
        entries = []
        for path, data in sorted(changed.items()):
            made = gh._request(token, "POST", base + "blobs",
                               {"content": base64.b64encode(data).decode(), "encoding": "base64"})
            entries.append({"path": path, "mode": "100644", "type": "blob", "sha": made["sha"]})
        new_tree = gh._request(token, "POST", base + "trees", {"base_tree": tree, "tree": entries})["sha"]
        from . import version
        commit = gh._request(token, "POST", base + "commits", {
            "message": "%s source: %d files" % (version.FULL, len(entries)), "tree": new_tree,
            "parents": [head]})["sha"]
        gh._request(token, "PATCH", base + "refs/heads/" + branch, {"sha": commit, "force": False})
        there = remote(token, full)
        wrong = [e["path"] for e in entries if there[3].get(e["path"]) != e["sha"]]
    except gh.GitHubError as error:
        why = str(error).replace(token, "***")[:250]
        if "not accessible" in why:
            why += "\nএই টোকেনে রিপোতে লেখার অনুমতি নেই (Contents: Read and write দিন)।"
        return "❌ push হয়নি, GitHub-এ কিছু বদলায়নি বা আংশিক হয়নি: " + why
    PLAN.unlink(missing_ok=True)
    if wrong:
        return "❌ আপলোডের পর যাচাই মেলেনি: " + ", ".join(wrong[:10])
    return ("✅ GitHub-এ আপলোড ও যাচাই হয়েছে: %d টা ফাইল\nhttps://github.com/%s/commit/%s"
            % (len(entries), full, commit))


def uploaded():
    full = repo()
    _, token = token_for(full)
    if not token:
        return "লেখার অনুমতিওয়ালা অ্যাকাউন্ট নেই।"
    try:
        there = remote(token, full)[3]
    except gh.GitHubError as error:
        return "রিপো পড়তে পারিনি: %s" % str(error).replace(token, "***")[:200]
    rows = sorted(p for p in there if not p.startswith("updates/"))
    return "%s-এ আছে %d টা ফাইল:\n%s%s" % (full, len(rows), "\n".join(rows[:400]),
                                            "\n... আরো %d টা" % (len(rows) - 400) if len(rows) > 400 else "")


def fix_git():
    """A stuck rebase is set aside with all its history; no file of AVA is touched."""
    git = os.path.join(TOP, ".git")
    if not any(os.path.exists(os.path.join(git, d)) for d in ("rebase-merge", "rebase-apply")):
        return "আটকে থাকা কোনো git rebase নেই। আপলোডের জন্য git লাগে না।"
    target = os.path.expanduser("~/ava_backup/git-%d" % time.time())
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.move(git, target)
    return ("আটকে থাকা git তথ্য সব commit সহ %s ফোল্ডারে সরিয়ে রাখলাম। AVA-র কোনো ফাইল বদলাইনি। "
            "এখন লিখুন: সোর্স আপলোড করো" % target)


def token_report(token):
    """Says which kind of token this is and what it may do."""
    if token.startswith("github_pat_"):
        return ("ধরন: fine-grained। শুধু বাছাই করা রিপোতে কাজ করবে; Contents: Read and write লাগবে। "
                "যে অ্যাকাউন্ট রিপোর মালিক, টোকেন তাকেই বানাতে হয়।")
    try:
        req = urllib.request.Request(gh.API + "/user", headers={
            "Authorization": "Bearer " + token, "User-Agent": "ava-agent"})
        with urllib.request.urlopen(req, timeout=20) as r:
            scopes = [s.strip() for s in r.headers.get("X-OAuth-Scopes", "").split(",") if s.strip()]
    except OSError:
        return "ধরন: classic। অনুমতির তালিকা পড়তে পারিনি।"
    text = "ধরন: classic। অনুমতি: %s।" % (", ".join(scopes) or "কিছু নেই")
    risky = [s for s in scopes if s in ("delete_repo", "admin:org", "admin:enterprise", "delete:packages")]
    if risky:
        text += ("\nসতর্কতা: %s অনুমতি AVA-র লাগে না। টোকেন ফাঁস হলে রিপো মুছে ফেলা যাবে; "
                 "শুধু repo আর workflow রাখা নিরাপদ।" % ", ".join(risky))
    return text
