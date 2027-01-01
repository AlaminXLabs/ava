"""Change several places in one step, with AVA's own backups."""

NAME = "apply_patch"
TOOLSET = "file"
DESCRIPTION = ('Several exact replacements at once. args: {"edits": [{"path": "a.py", '
               '"old": "exact text", "new": "new text"}]}. Each old text must appear exactly once.')


def _edits(args):
    edits = args.get("edits")
    if not isinstance(edits, list) or not 0 < len(edits) <= 20:
        return []
    return [dict(e, action="patch") for e in edits if isinstance(e, dict)]


def check(args):
    from . import REGISTRY
    levels = [REGISTRY["files"].check(e) for e in _edits(args)]
    for wanted in ("deny", "danger", "ask"):
        for level, reason in levels:
            if level == wanted:
                return level, reason
    return ("ask", "changes files") if levels else ("deny", "need 1 to 20 edits")


def summarize(args):
    return "patch " + ", ".join(sorted({str(e.get("path")) for e in _edits(args)}))


def run(args, cwd=None):
    import os
    from . import REGISTRY
    edits, texts = _edits(args), {}
    try:
        for e in edits:  # check everything first, so a half-done patch does not happen
            path = os.path.join(cwd or os.getcwd(), os.path.expanduser(str(e.get("path", ""))))
            if path not in texts:
                with open(path, encoding="utf-8") as f:
                    texts[path] = f.read()
            old = str(e.get("old", ""))
            if not old or texts[path].count(old) != 1:
                return "ERROR: in %s the old text appears %d times; nothing changed" % (
                    e.get("path"), texts[path].count(old) if old else 0)
            texts[path] = texts[path].replace(old, str(e.get("new", "")))
    except (OSError, ValueError) as err:
        return "ERROR: %s; nothing changed" % err
    results = [REGISTRY["files"].run(e, cwd=cwd) for e in edits]
    return "\n".join(results)
