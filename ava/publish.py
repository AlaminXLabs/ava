import fnmatch
import re
import time
from pathlib import Path

from . import config
from .providers import github as gh

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".ava", "venv", ".venv", "dist", "build",
             ".pytest_cache", ".mypy_cache", ".cache", ".idea", ".vscode"}
SKIP_NAMES = {"history.json", "config.json", ".env"}
SKIP_SUFFIX = (".pyc", ".tmp", ".log")
SKIP_PATTERNS = ("*.bak", "*.bak[0-9]*", "*.backup", "*.before_*", "*.phase*-backup", "*.orig", "*.rej",
                 "*~", "*.swp", ".DS_Store")
MAX_BYTES = 300000
SECRET_RES = [
    re.compile(r"sk-or-v1-[A-Za-z0-9]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    re.compile(r"\b[0-9]{8,10}:[A-Za-z0-9_-]{30,}"),
]


def is_skipped(name):
    """Files that are never uploaded (backups, caches, empty leftovers) and never listed."""
    return (name in SKIP_NAMES or name.endswith(SKIP_SUFFIX)
            or any(fnmatch.fnmatch(name, pat) for pat in SKIP_PATTERNS))


def collect(root=ROOT):
    files = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        skip_dir = any(
            part in SKIP_DIRS or part.endswith(".egg-info") for part in rel.parts[:-1]
        )
        if skip_dir or is_skipped(p.name):
            continue
        size = p.stat().st_size
        if (size == 0 and p.name != "__init__.py") or size > MAX_BYTES:
            continue
        try:
            text = p.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        files.append((rel.as_posix(), text))
    return files


def find_secrets(files, cfg):
    exact = [s for s in (cfg["github"]["token"], cfg["openrouter"]["api_key"]) if s]
    bad = []
    for rel, text in files:
        if any(s in text for s in exact) or any(r.search(text) for r in SECRET_RES):
            bad.append(rel)
    return bad


def _upload(token, repo, rel, text):
    msg = "Update %s via AVA" % rel
    try:
        gh.put_file(token, repo, rel, text, msg)
    except gh.GitHubError as e:
        if "409" not in str(e):
            raise
        time.sleep(1.5)
        gh.put_file(token, repo, rel, text, msg)


def publish(cfg, name="ava", on_progress=None):
    token = cfg["github"]["token"]
    user = cfg["github"]["user"]
    if not token:
        return "ERROR: no GitHub token. Run: ava github"
    if not (ROOT / "pyproject.toml").exists():
        return "ERROR: run from the AVA source folder (pyproject.toml missing)"
    files = collect()
    bad = find_secrets(files, cfg)
    if bad:
        return "ABORTED: possible secrets in: %s. Nothing uploaded." % ", ".join(bad)
    repo = user + "/" + name
    created = False
    try:
        info = gh._request(token, "GET", "/repos/" + repo)
        if info.get("private"):
            return "ABORTED: repo %s exists but is private. Nothing uploaded." % repo
    except gh.GitHubError as e:
        if "HTTP 404" not in str(e):
            raise
        gh.create_repo(
            token, name, False,
            "AVA - Autonomous AI Agent by AlaminXLabs (Think, Plan, Execute, Evolve)",
        )
        created = True
        time.sleep(2)
    done = 0
    for rel, text in files:
        _upload(token, repo, rel, text)
        done += 1
        if on_progress:
            on_progress("%d/%d %s" % (done, len(files), rel))
    return "published %d files%s: https://github.com/%s" % (
        done, " (new repo)" if created else "", repo)


def cmd_publish(args):
    """ava publish [yes]: commit and push the changed source files."""
    from . import push_changes as p
    if not (Path(p.TOP) / ".git").exists():
        for spot in (Path.cwd(), Path.home() / "ava", Path.home() / "downloads" / "ava"):
            if (spot / ".git").exists() and (spot / "ava" / "publish.py").exists():
                p.TOP = str(spot)
                break
    text = p.plan()
    print(text.replace("publish yes", "yes"))
    if not text.startswith("আপলোড হবে"):
        return 0
    if args[:1] != ["yes"] and input("> ").strip().lower() != "yes":
        print("বাতিল।")
        return 0
    result = p.push()
    print(result)
    return 0 if result.startswith("✅") else 1


# AI_CODE_SKIP
from . import aiedits as _aiedits

_all_collect = collect


def collect(root=ROOT):
    mine = set(_aiedits.all_files())
    return [item for item in _all_collect(root) if item[0] not in mine]
