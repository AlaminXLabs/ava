"""Secret keys kept in ~/.ava/env (permissions 600) and loaded as environment variables."""
import os
import re

from .cronlib import HOME

FILE = HOME / "env"
NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{2,40}$")
_cache = {"mtime": None}


def read():
    out = {}
    try:
        for line in FILE.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def load_env():
    """Put saved keys into os.environ (a variable you exported yourself wins)."""
    try:
        mt = FILE.stat().st_mtime
    except OSError:
        return
    if _cache["mtime"] == mt:
        return
    _cache["mtime"] = mt
    for k, v in read().items():
        os.environ.setdefault(k, v)


def _write(data):
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text("".join("%s=%s\n" % kv for kv in sorted(data.items())))
    os.chmod(str(tmp), 0o600)
    os.replace(str(tmp), str(FILE))
    _cache["mtime"] = None


def set_key(name, value):
    if not NAME_RE.match(name) or not value or "\n" in value:
        raise ValueError("bad key name or empty value")
    data = read()
    data[name] = value
    _write(data)
    os.environ[name] = value


def remove_key(name):
    data = read()
    found = data.pop(name, None) is not None
    _write(data)
    os.environ.pop(name, None)
    return found


def names():
    return sorted(read())
