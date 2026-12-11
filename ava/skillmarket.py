"""AVA Local Skill Marketplace: inspect and install GitHub skills safely."""
import hashlib
import json
import re
import urllib.parse
import urllib.request
import urllib.error
import tarfile
import io
from datetime import datetime, timezone
from pathlib import Path

from .cronlib import HOME

REGISTRY = HOME / "skill-registry.json"
BACKUPS = HOME / "skill-market-backups"
MAX_FILES = 30
MAX_FILE_SIZE = 128 * 1024
MAX_TOTAL_SIZE = 512 * 1024
SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{1,40}$")


def _request(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "AVA-Agent-AlaminXLabs",
        "Accept": "application/vnd.github+json",
    })
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            data = response.read(MAX_TOTAL_SIZE + 1)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise ValueError("GitHub repository or file not found")
        if e.code == 403:
            raise ValueError("GitHub API rate limit or access denied")
        raise ValueError("GitHub request failed: HTTP %s" % e.code)
    if len(data) > MAX_TOTAL_SIZE:
        raise ValueError("GitHub response is too large")
    return json.loads(data.decode("utf-8"))


def _raw(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "AVA-Agent-AlaminXLabs"
    })
    with urllib.request.urlopen(req, timeout=25) as response:
        data = response.read(MAX_FILE_SIZE + 1)
    if len(data) > MAX_FILE_SIZE:
        raise ValueError("File is too large")
    return data.decode("utf-8")


def _repo(source):
    source = str(source).strip()
    if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", source):
        owner, repo = source.split("/", 1)
        return owner, repo.removesuffix(".git"), ""
    parsed = urllib.parse.urlparse(source)
    if parsed.scheme != "https" or parsed.hostname not in (
        "github.com", "www.github.com"
    ):
        raise ValueError("Use owner/repository or an HTTPS GitHub URL")
    parts = [x for x in parsed.path.strip("/").split("/") if x]
    if len(parts) < 2:
        raise ValueError("GitHub URL must include owner and repository")
    owner, repo = parts[0], parts[1].removesuffix(".git")
    path = ""
    if len(parts) >= 4 and parts[2] in ("tree", "blob"):
        path = "/".join(parts[4:])
    elif len(parts) > 2:
        raise ValueError("Unsupported GitHub URL format")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", owner):
        raise ValueError("Invalid GitHub owner")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", repo):
        raise ValueError("Invalid GitHub repository")
    return owner, repo, path.strip("/")


def _safe_path(path):
    normalized = str(path).replace("\\", "/")
    parts = normalized.split("/")
    return (
        bool(normalized)
        and not normalized.startswith("/")
        and all(x not in ("", ".", "..") for x in parts)
        and not any(":" in x for x in parts)
    )


def _manifest():
    try:
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_manifest(data):
    HOME.mkdir(parents=True, exist_ok=True)
    temp = REGISTRY.with_suffix(".json.tmp")
    temp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temp.replace(REGISTRY)


def search(query, limit=8):
    query = str(query).strip()
    if not query:
        raise ValueError("Search query is required")
    limit = min(max(int(limit), 1), 10)
    q = urllib.parse.quote(query + " skill")
    data = _request(
        "https://api.github.com/search/repositories?q=%s&per_page=%d"
        % (q, limit)
    )
    return [{
        "repo": item.get("full_name", ""),
        "description": item.get("description") or "",
        "url": item.get("html_url", ""),
        "stars": item.get("stargazers_count", 0),
        "license": (item.get("license") or {}).get("spdx_id", "UNKNOWN"),
    } for item in data.get("items", [])]


def inspect(source):
    owner, repo, requested_path = _repo(source)
    base = "https://api.github.com/repos/%s/%s" % (owner, repo)
    info = _request(base)
    branch = info.get("default_branch") or "main"
    branch_info = _request(
        base + "/branches/" + urllib.parse.quote(branch, safe="")
    )
    commit = branch_info.get("commit", {}).get("sha", "")
    tree = _request(
        base + "/git/trees/" + urllib.parse.quote(branch, safe="/")
        + "?recursive=1"
    )
    if tree.get("truncated"):
        raise ValueError("Repository tree is too large")

    entries = tree.get("tree", [])
    candidates = [
        x for x in entries
        if x.get("type") == "blob"
        and x.get("path", "").endswith("/SKILL.md")
        or x.get("type") == "blob" and x.get("path") == "SKILL.md"
    ]

    if requested_path:
        wanted = requested_path.rstrip("/")
        if wanted.endswith("SKILL.md"):
            candidates = [
                x for x in candidates if x.get("path") == wanted
            ]
        else:
            candidates = [
                x for x in candidates
                if x.get("path") == wanted + "/SKILL.md"
            ]
    elif len(candidates) > 1:
        raise ValueError(
            "Multiple skills found. Specify a skill folder in the GitHub URL"
        )

    if not candidates:
        raise ValueError("No SKILL.md found at the requested location")

    skill_file = candidates[0]["path"]
    folder = skill_file.rsplit("/", 1)[0] if "/" in skill_file else ""
    selected = []

    for item in entries:
        path = item.get("path", "")
        if item.get("type") != "blob":
            continue
        if item.get("mode") == "120000":
            raise ValueError("Repository contains a symlink: " + path)

        in_skill = (
            path.startswith(folder + "/") if folder
            else "/" not in path
        )
        is_root_license = (
            "/" not in path
            and Path(path).name.lower().startswith(
                ("license", "copying", "notice")
            )
        )
        if not in_skill and not is_root_license:
            continue

        rel = path[len(folder):].lstrip("/") if in_skill and folder else path
        if not _safe_path(rel):
            raise ValueError("Unsafe file path: " + rel)
        if len(selected) >= MAX_FILES:
            raise ValueError("Skill contains too many files")
        if item.get("size", 0) > MAX_FILE_SIZE:
            raise ValueError("File too large: " + rel)
        selected.append((rel, path))

    files = {}
    total = 0
    encoded_branch = urllib.parse.quote(branch, safe="/")
    for rel, path in selected:
        raw_url = (
            "https://raw.githubusercontent.com/%s/%s/%s/%s"
            % (
                owner, repo, encoded_branch,
                urllib.parse.quote(path, safe="/"),
            )
        )
        content = _raw(raw_url)
        total += len(content.encode("utf-8"))
        if total > MAX_TOTAL_SIZE:
            raise ValueError("Skill download exceeds size limit")
        files[rel] = content

    skill_rel = (
        skill_file[len(folder):].lstrip("/") if folder else skill_file
    )
    skill_text = files.get(skill_rel)
    if not skill_text:
        raise ValueError("SKILL.md could not be downloaded")

    from .tools import skills
    meta, body = skills.parse(skill_text)
    name = str(meta.get("name", "")).strip().lower()
    if not SLUG.fullmatch(name):
        raise ValueError("SKILL.md needs a valid frontmatter name")
    if not str(meta.get("description", "")).strip():
        raise ValueError("SKILL.md needs a description in frontmatter")

    for rel, content in files.items():
        problem = skills.scan(content)
        if problem:
            raise ValueError(
                "Safety scan blocked %s: %s" % (rel, problem)
            )

    metadata = meta.get("metadata", {})
    ava_meta = {}
    if isinstance(metadata, dict):
        ava_meta = metadata.get("ava", metadata.get("hermes", {}))
    category = (
        str(ava_meta.get("category", "")).strip()
        if isinstance(ava_meta, dict) else ""
    )
    if category and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,30}", category):
        raise ValueError("Invalid skill category in frontmatter")

    license_files = [
        p for p in files
        if Path(p).name.lower().startswith(("license", "copying", "notice"))
    ]
    license_id = (info.get("license") or {}).get("spdx_id", "UNKNOWN")
    if not license_files:
        license_id = "UNKNOWN"

    return {
        "name": name,
        "description": str(meta.get("description", "")),
        "category": category or None,
        "repo": owner + "/" + repo,
        "branch": branch,
        "commit": commit,
        "source": "https://github.com/%s/%s/tree/%s/%s"
                  % (owner, repo, branch, folder),
        "folder": folder,
        "license": license_id,
        "license_files": license_files,
        "files": files,
        "skill_text": skill_text,
        "sha256": hashlib.sha256(
            skill_text.encode("utf-8")
        ).hexdigest(),
    }


def _backup_skill(name):
    from .tools import skills
    p = skills.path(name)
    if p is None:
        return None
    BACKUPS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = BACKUPS / (name + "-" + stamp + ".tar.gz")
    root = p.parent if p.name == "SKILL.md" else p
    with tarfile.open(target, "w:gz") as archive:
        archive.add(root, arcname=name)
    return str(target)



def install(data, approved=False, update=False):
    if not approved:
        raise ValueError("Explicit user approval is required")

    from .tools import skills

    name = str(data.get("name", "")).strip().lower()
    if not SLUG.fullmatch(name):
        raise ValueError("Invalid skill name")

    existing = skills.path(name)
    if existing and not update:
        raise ValueError("Skill already exists; use update after inspection")
    if not existing and update:
        raise ValueError("Skill is not installed")

    skill_text = data.get("skill_text")
    files = data.get("files", {})

    if not isinstance(skill_text, str) or not skill_text:
        raise ValueError("Missing SKILL.md content")
    if not isinstance(files, dict) or len(files) > MAX_FILES:
        raise ValueError("Invalid supporting files")

    total = len(skill_text.encode("utf-8"))
    if total > MAX_FILE_SIZE:
        raise ValueError("SKILL.md is too large")

    for rel, content in files.items():
        if not isinstance(rel, str) or not isinstance(content, str):
            raise ValueError("Invalid file entry")
        if not _safe_path(rel):
            raise ValueError("Unsafe supporting file path: " + str(rel))
        total += len(content.encode("utf-8"))
        if len(content.encode("utf-8")) > MAX_FILE_SIZE:
            raise ValueError("File too large: " + rel)
        if total > MAX_TOTAL_SIZE:
            raise ValueError("Skill exceeds total size limit")
        problem = skills.scan(content)
        if problem:
            raise ValueError("Safety scan blocked %s: %s" % (rel, problem))

    problem = skills.scan(skill_text)
    if problem:
        raise ValueError("Safety scan blocked SKILL.md: " + problem)

    meta, _ = skills.parse(skill_text)
    if str(meta.get("name", "")).strip().lower() != name:
        raise ValueError("Skill name does not match SKILL.md frontmatter")
    if not str(meta.get("description", "")).strip():
        raise ValueError("Skill description is missing")

    backup = _backup_skill(name) if existing else None
    old_parent = None
    if existing:
        old_root = existing.parent if existing.name == "SKILL.md" else existing
        old_parent = old_root.parent

    try:
        if existing and not skills.remove(name):
            raise ValueError("Could not replace existing skill")

        ok, message = skills.write(
            name, skill_text, data.get("category"), "upsert"
        )
        if not ok:
            raise ValueError(message)

        license_texts = {}
        for rel, content in files.items():
            base = Path(rel).name.lower()
            is_root_license = (
                "/" not in rel
                and base.startswith(("license", "copying", "notice"))
            )
            if is_root_license:
                license_texts[rel] = content
                continue

            target = skills._support(name, rel)
            if isinstance(target, str):
                raise ValueError(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

        registry = _manifest()
        registry[name] = {
            "name": name,
            "description": data.get("description", ""),
            "repo": data.get("repo", ""),
            "source": data.get("source", ""),
            "branch": data.get("branch", ""),
            "commit": data.get("commit", ""),
            "license": data.get("license", "UNKNOWN"),
            "license_files": data.get("license_files", []),
            "license_texts": license_texts,
            "sha256": data.get("sha256", ""),
            "installed_at": timestamp(),
            "backup": backup,
        }
        _save_manifest(registry)

    except Exception:
        current = skills.path(name)
        if current is not None:
            skills.remove(name)

        if backup and old_parent:
            old_parent.mkdir(parents=True, exist_ok=True)
            with tarfile.open(backup, "r:gz") as archive:
                archive.extractall(old_parent, filter="data")
        raise

    return "Installed skill: %s" % name

def installed():
    return _manifest()


def info(name):
    return _manifest().get(str(name), {})


def remove(name, approved=False):
    if not approved:
        raise ValueError("Explicit user approval is required")
    from .tools import skills
    name = str(name).strip().lower()
    record = _manifest()
    if name not in record:
        raise ValueError("Skill is not registered in the marketplace")
    backup = _backup_skill(name)
    if not skills.remove(name):
        raise ValueError("Could not remove skill")
    record.pop(name, None)
    _save_manifest(record)
    return "Removed skill: %s (backup: %s)" % (name, backup)


def timestamp():
    return datetime.now(timezone.utc).isoformat()
