"""Messaging platform adapters for the shared Gateway (see ava/core/channel.py).

An adapter is a Python file with:
    NAME = "myplatform"
    DESCRIPTION = "one line"
    def create(cfg): return <Channel subclass instance>   # cfg = channels.myplatform in config
Built-in adapters live in this folder; your own go in ~/.ava/channels/ (they
are safety-scanned first, and blocked if they use eval/exec/os.system etc.).
Files starting with _ are ignored (see _template.py).
"""
import importlib
import importlib.util
import pkgutil

from ..core import codescan


def _user_dir():
    from ..cronlib import HOME
    return HOME / "channels"


def _ok(mod):
    return isinstance(getattr(mod, "NAME", None), str) and callable(
        getattr(mod, "create", None))


def available():
    """({name: module}, {name: error text}) for built-in and user adapters."""
    found, errors = {}, {}
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda i: i.name):
        if info.name.startswith("_"):
            continue
        try:
            mod = importlib.import_module("." + info.name, __name__)
            if _ok(mod):
                found[mod.NAME] = mod
        except Exception as e:
            errors[info.name] = "%s: %s" % (type(e).__name__, e)
    d = _user_dir()
    if d.is_dir():
        for p in sorted(d.glob("*.py")):
            if p.name.startswith("_"):
                continue
            try:
                verdict, why = codescan.scan(p.read_text())
                if verdict == "block":
                    raise ValueError("blocked by safety scan: " + ", ".join(
                        "line %s %s" % (f.line, f.rule) for f in why[:3]))
                spec = importlib.util.spec_from_file_location(
                    "ava_user_channel_" + p.stem, str(p))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                if not _ok(mod):
                    raise ValueError("needs NAME and create(cfg)")
                if mod.NAME in found:
                    raise ValueError("name '%s' already used" % mod.NAME)
                found[mod.NAME] = mod
            except Exception as e:
                errors[p.stem] = "%s: %s" % (type(e).__name__, e)
    return found, errors
