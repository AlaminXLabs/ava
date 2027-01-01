"""An approved tool or skill becomes part of AVA's source: ava/built_tools and ava/built_skills."""
import hashlib
import importlib.util
import json
import os
import shutil
import time

from .cronlib import HOME

ROOT = os.path.dirname(os.path.realpath(__file__))
TOOLS = os.path.join(ROOT, "built_tools")
SKILLS = os.path.join(ROOT, "built_skills")
MANIFEST = os.path.join(TOOLS, "manifest.json")


def manifest():
    try:
        with open(MANIFEST, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(data):
    os.makedirs(TOOLS, exist_ok=True)
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def _put(source, target):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if os.path.isfile(target):
        keep = os.path.join(str(HOME), "built_old", "%d-%s" % (time.time(), os.path.basename(target)))
        os.makedirs(os.path.dirname(keep), exist_ok=True)
        shutil.copy(target, keep)
    shutil.copy(source, target)


def tool(name):
    """Copy one tested tool into the source. -> a line for the owner, or ''."""
    from . import source
    path = os.path.join(str(HOME), "user_tools", name + ".py")
    if not os.path.isfile(path) or not os.path.isfile(path[:-3] + ".tests.json"):
        return ""
    with open(path, "rb") as f:
        data = f.read()
    if source.secret(data):
        return "টুলে গোপন কী-র মতো লেখা আছে, তাই সোর্সে যোগ করিনি।"
    rows = manifest()
    mark = hashlib.sha256(data).hexdigest()
    old = rows.get(name, {})
    if old.get("sha256") == mark:
        return ""
    target = os.path.join(TOOLS, name + ".py")
    _put(path, target)
    with open(target, "rb") as f:
        if f.read() != data:
            return "সোর্সে যোগ যাচাই হয়নি।"
    rows[name] = {"sha256": mark, "version": old.get("version", 0) + 1, "approved": time.strftime("%Y-%m-%d"),
                  "status": "INSTALLED"}
    _save(rows)
    return ("'%s' টুল সোর্স কোডে যোগ হয়েছে (ava/built_tools, ভার্সন %d)। GitHub-এ পাঠাতে বলুন: সোর্স আপলোড করো"
            % (name, rows[name]["version"]))


def forget(name):
    rows = manifest()
    if rows.pop(name, None) is None:
        return
    path = os.path.join(TOOLS, name + ".py")
    if os.path.isfile(path):
        keep = os.path.join(str(HOME), "built_old", "%d-%s.py" % (time.time(), name))
        os.makedirs(os.path.dirname(keep), exist_ok=True)
        shutil.move(path, keep)
    _save(rows)


def skill(name):
    from . import source
    path = os.path.join(str(HOME), "skills", name, "SKILL.md")
    if not os.path.isfile(path):
        return ""
    with open(path, "rb") as f:
        if source.secret(f.read()):
            return "স্কিলে গোপন কী-র মতো লেখা আছে, তাই সোর্সে যোগ করিনি।"
    _put(path, os.path.join(SKILLS, name, "SKILL.md"))
    return "'%s' স্কিল সোর্স কোডে যোগ হয়েছে (ava/built_skills)।" % name


def load_into(registry, wrap):
    """Register the promoted tools, and give a fresh phone the promoted skills."""
    for name in manifest():
        path = os.path.join(TOOLS, name + ".py")
        try:
            spec = importlib.util.spec_from_file_location("ava_built_" + name, path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if mod.NAME not in registry:
                registry[mod.NAME] = wrap(mod)
        except Exception as error:  # one bad tool must not stop AVA
            print("warning: built tool %s failed to load: %s" % (name, error))
    if os.path.isdir(SKILLS):
        for name in os.listdir(SKILLS):
            target = os.path.join(str(HOME), "skills", name, "SKILL.md")
            if not os.path.exists(target):
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy(os.path.join(SKILLS, name, "SKILL.md"), target)


def attach(maketool, skill_learning):
    plain_run, plain_approve = maketool.run, skill_learning.approve

    def run(args, cwd=None):
        result = plain_run(args, cwd)
        if not str(result).startswith("ERROR"):
            action = str(args.get("action", ""))
            name = str(args.get("name", "")).strip().lower().replace("-", "_").replace(" ", "_")
            try:
                if action == "create":
                    line = tool(name)
                    result += "\n" + line if line else ""
                elif action == "delete":
                    forget(name)
            except OSError as error:
                result += "\nসোর্সে যোগ হয়নি: %s" % error
        return result

    def approve(name):
        ok, message = plain_approve(name)
        if ok:
            try:
                message += "\n" + skill(str(name).strip().lower())
            except OSError as error:
                message += "\nসোর্সে যোগ হয়নি: %s" % error
        return ok, message

    maketool.run, skill_learning.approve = run, approve
