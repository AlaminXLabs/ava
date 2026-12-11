"""Skill packs: export / inspect / import skills as .zip (Phase 2, step 3).

Compatible with the Agent Skills layout (agentskills.io): a folder holding
SKILL.md (frontmatter: name, description, optional license, compatibility,
metadata, allowed-tools) plus scripts/ references/ assets/ ...
Additive: nothing calls it yet. It reuses ava.tools.skills for parsing,
saving and the text safety scan, and ava.core.codescan for .py scripts.
Nothing is installed unless install() gets confirmed=True.
Python 3.8 compatible, standard library only.
"""
import re
import zipfile

from . import codescan

NAME_RX = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_FILES = 60
MAX_TOTAL = 2 * 1024 * 1024
LICENSE_FILES = ("LICENSE", "LICENSE.txt", "LICENSE.md")


def _sk():
    from ..tools import skills  # late import: avoids circular imports
    return skills


def spec_issues(meta, dirname):
    """Problems against the Agent Skills rules (empty list = compatible)."""
    out = []
    name = str(meta.get("name", ""))
    if not name or len(name) > 64 or not NAME_RX.match(name):
        out.append("name must be 1-64 chars: lowercase letters, digits, single hyphens")
    if name and name != dirname:
        out.append("name '%s' must equal the folder name '%s'" % (name, dirname))
    desc = str(meta.get("description", "")).strip()
    if not desc or len(desc) > 1024:
        out.append("description must be 1-1024 characters")
    if len(str(meta.get("compatibility", ""))) > 500:
        out.append("compatibility must be at most 500 characters")
    if "metadata" in meta and not isinstance(meta["metadata"], dict):
        out.append("metadata must be a key/value map")
    return out


def export_skill(name, dest_dir):
    """Write <dest_dir>/<name>.zip with the skill folder. Returns the path."""
    sk = _sk()
    p = sk.path(name)
    if p is None:
        raise ValueError("no such skill: %s" % name)
    if sk.is_legacy(p):
        raise ValueError("old single-file skill; migrate it first (ava-skills migrate)")
    import os
    os.makedirs(str(dest_dir), exist_ok=True)
    out = os.path.join(str(dest_dir), name + ".zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(p.parent.rglob("*")):
            if f.is_file() and not f.is_symlink() and f.name != "SKILL.md.prev":
                z.write(str(f), "%s/%s" % (name, f.relative_to(p.parent).as_posix()))
    return out


def _layout(z):
    """(dirname, [file names], problems) after structural checks."""
    infos = [i for i in z.infolist() if not i.filename.endswith("/")]
    problems = []
    if not infos:
        return "", [], ["zip is empty"]
    if len(infos) > MAX_FILES:
        problems.append("too many files (max %d)" % MAX_FILES)
    if sum(i.file_size for i in infos) > MAX_TOTAL:
        problems.append("unpacked size over %d bytes" % MAX_TOTAL)
    tops = set()
    sk = _sk()
    for i in infos:
        n = i.filename
        parts = n.split("/")
        if n.startswith("/") or "\\" in n or ".." in parts or ":" in parts[0]:
            problems.append("unsafe path: %s" % n)
            continue
        tops.add(parts[0])
        rest = parts[1:]
        if len(parts) < 2:
            problems.append("file outside the skill folder: %s" % n)
        elif len(rest) == 1 and rest[0] not in ("SKILL.md",) + LICENSE_FILES:
            problems.append("unexpected top-level file: %s" % n)
        elif len(rest) > 1 and rest[0] not in sk.SUBDIRS:
            problems.append("unexpected folder: %s" % n)
        if (i.external_attr >> 28) == 0xA:  # symlink
            problems.append("symlink not allowed: %s" % n)
    if len(tops) != 1:
        problems.append("zip must hold exactly one skill folder")
    dirname = sorted(tops)[0] if tops else ""
    return dirname, [i.filename for i in infos], problems


def inspect(zip_path):
    """Read-only report: dict(name, problems, warnings, verdict, files).

    verdict: ok | review | block. Nothing is extracted or run."""
    sk = _sk()
    with zipfile.ZipFile(str(zip_path)) as z:
        dirname, files, problems = _layout(z)
        warnings = []
        meta = {}
        main = dirname + "/SKILL.md"
        if main not in files:
            problems.append("SKILL.md is missing")
        elif not problems:
            text = z.read(main).decode("utf-8", "replace")
            meta, _body = sk.parse(text)
            problems += spec_issues(meta, dirname)
            if not sk.SLUG.match(dirname):
                problems.append("folder name is not a valid AVA skill name")
            why = sk.scan(text)
            if why:
                problems.append("SKILL.md: " + why)
            for n in files:
                rel = n[len(dirname) + 1:]
                if not rel.startswith("scripts/"):
                    continue
                code = z.read(n).decode("utf-8", "replace")
                if rel.endswith(".py"):
                    v, found = codescan.scan(code)
                    if v == "block":
                        problems.append("%s blocked by code scan (%s)" % (
                            rel, found[0].rule))
                    elif v == "review":
                        warnings.append("%s needs review (%s)" % (rel, found[0].rule))
                else:
                    why = sk.scan(code)
                    if why:
                        problems.append("%s: %s" % (rel, why))
                    else:
                        warnings.append("%s is an executable script" % rel)
    verdict = "block" if problems else ("review" if warnings else "ok")
    return {"name": dirname, "problems": problems, "warnings": warnings,
            "verdict": verdict, "files": files, "meta": meta}


def install(zip_path, confirmed=False):
    """Install a pack. Returns (ok, message). Refuses unless confirmed=True,
    the verdict is not 'block', and no skill with that name exists."""
    rep = inspect(zip_path)
    if rep["verdict"] == "block":
        return False, "blocked: " + "; ".join(rep["problems"][:3])
    if not confirmed:
        return False, "needs the owner's confirmation (verdict: %s)" % rep["verdict"]
    sk = _sk()
    name = rep["name"]
    if sk.path(name) is not None:
        return False, "skill '%s' already exists; remove or rename it first" % name
    with zipfile.ZipFile(str(zip_path)) as z:
        for n in rep["files"]:
            target = sk.DIR / n
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(n))
    return True, "installed skill: %s (%s)" % (name, rep["verdict"])
