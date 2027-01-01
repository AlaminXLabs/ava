"""15 programmer tools. They read code and text; nothing is run or changed."""
import ast
import json
import re
import uuid

from ..packbase import num, pack, safe_path, text, whole


def source(a):
    if a.get("path"):
        path = safe_path(a["path"], a.get("_cwd"))
        if path.stat().st_size > 2 * 1024 * 1024:
            raise ValueError("file is larger than 2 MB")
        return path.read_text(encoding="utf-8", errors="replace")
    return text(a, "code")


def syntax(a):
    try:
        ast.parse(source(a))
        return "syntax is correct"
    except SyntaxError as e:
        return "line %s: %s" % (e.lineno, e.msg)


def outline(a):
    return ["%s %s (line %d)" % ("class" if isinstance(n, ast.ClassDef) else "def", n.name, n.lineno)
            for n in ast.walk(ast.parse(source(a)))
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]


def brackets(a):
    stack, line, pairs = [], 1, {")": "(", "]": "[", "}": "{"}
    for c in source(a):
        line += c == "\n"
        if c in "([{":
            stack.append((c, line))
        elif c in pairs:
            if not stack or stack.pop()[0] != pairs[c]:
                return "extra %s at line %d" % (c, line)
    return "not closed: %s from line %d" % stack[-1] if stack else "brackets match (strings are not skipped)"


def diff_keys(a):
    x, y = json.loads(text(a, "first")), json.loads(text(a, "second"))
    return {"added": sorted(set(y) - set(x)), "removed": sorted(set(x) - set(y)),
            "changed": sorted(k for k in set(x) & set(y) if x[k] != y[k])}


def human(a):
    size = float(num(a, "bytes"))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return "%.2f %s" % (size, unit)
        size /= 1024


def luminance(value):
    value = value.lstrip("#")
    parts = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = [p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a):
    high, low = sorted((luminance(a["first"]), luminance(a["second"])), reverse=True)
    ratio = (high + 0.05) / (low + 0.05)
    return {"ratio": ratio, "readable": "yes" if ratio >= 4.5 else "no"}


def ratio(a):
    import math
    w, h = whole(a, "width", 1), whole(a, "height", 1)
    g = math.gcd(w, h)
    return "%d:%d" % (w // g, h // g)


def java_names(a):
    code = source(a)
    return {"classes": re.findall(r"\b(?:class|interface)\s+(\w+)", code),
            "methods": re.findall(r"(?:public|private|protected|static)[\w<>\[\] ]*\s(\w+)\s*\(", code)}


CODE = {"code": "def a():\n    return (1)\n"}

TOOLS = {
    "python_syntax": (syntax, "code or path", CODE),
    "python_outline": (outline, "code or path", CODE),
    "bracket_check": (brackets, "code or path", CODE),
    "java_outline": (java_names, "code or path", {"code": "class A { public void go() {} }"}),
    "import_list": (lambda a: sorted(set(re.findall(r"^\s*(?:from|import)\s+([\w.]+)", source(a), re.M))),
                    "code or path", {"code": "import os\nfrom a.b import c"}),
    "long_lines": (lambda a: [i for i, s in enumerate(source(a).splitlines(), 1) if len(s) > num(a, "limit", 110)],
                   "code or path, limit", CODE),
    "tabs_to_spaces": (lambda a: source(a).expandtabs(whole(a, "size", 1, 8, 4)), "code or path, size", CODE),
    "json_keys_diff": (diff_keys, "first, second (JSON objects)", {"first": '{"a":1}', "second": '{"b":2}'}),
    "new_uuid": (lambda a: str(uuid.uuid4()), "", {}),
    "human_size": (human, "bytes", {"bytes": 415236096}),
    "color_contrast": (contrast, "first, second (#rrggbb)", {"first": "#000000", "second": "#ffffff"}),
    "aspect_ratio": (ratio, "width, height", {"width": 1080, "height": 2400}),
    "px_to_dp": (lambda a: num(a, "px") / (num(a, "dpi", 420) / 160), "px, dpi", {"px": 84}),
    "android_package_check": (lambda a: "valid" if re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+",
                                                                  text(a, "name")) else "not valid",
                              "name", {"name": "com.alaminxlabs.avachat"}),
    "constant_name": (lambda a: re.sub(r"[^A-Za-z0-9]+", "_", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text(a)))
                      .strip("_").upper(), "text", {"text": "maxFileSize"}),
}

pack(globals(), "pack_coder", "Programmer helpers",
     "code|python|java|syntax|uuid|android|color|কোড|প্রোগ্রাম|অ্যাপ", TOOLS)
