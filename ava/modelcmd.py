"""ava-model: install and use local Hugging Face models."""
import os
import sys
import time
from pathlib import Path

from . import config
from . import localmodel as L

MODEL_FILE = L.HOME / "local_server.model"


class _Null(object):
    def write(self, s):
        pass

    def flush(self):
        pass


def _healthy():
    try:
        with L._get("http://127.0.0.1:%d/health" % L.PORT, timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def ensure(name):
    """Make sure the local server runs this model (start it if not)."""
    try:
        current = MODEL_FILE.read_text().strip()
    except OSError:
        current = ""
    if current == name and _healthy():
        return
    L.start(name, out=_Null())
    MODEL_FILE.write_text(name)


def use(name, first=False):
    if not any(m["name"] == name for m in L._meta()):
        raise RuntimeError("unknown model; see: ava-model list")
    cfg = config.load()
    plist = [p for p in cfg.get("providers", []) if p.get("name") != "local"]
    entry = {"name": "local", "type": "custom",
             "base_url": "http://127.0.0.1:%d/v1" % L.PORT, "api_key": "local",
             "model": name, "enabled": True, "tags": []}
    if first:
        plist.insert(0, entry)
    else:
        plist.append(entry)
    cfg["providers"] = plist
    config.save(cfg)


def find_models(dirs=None, depth=3):
    """GGUF files already on the phone that are not registered yet."""
    known = {m["file"] for m in L._meta()}
    roots = dirs if dirs is not None else [Path.home() / "storage" / "downloads", Path.home() / "storage" / "shared",
                                            Path("/sdcard/Download"), Path.home()]
    found, seen = [], set()
    for root in roots:
        if not root.is_dir():
            continue
        base = len(root.parts)
        for dirpath, dirnames, files in os.walk(str(root)):
            if len(Path(dirpath).parts) - base >= depth:
                dirnames[:] = []
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("node_modules", "__pycache__")]
            for f in files:
                p = os.path.join(dirpath, f)
                if f.lower().endswith(".gguf") and not f.endswith(".part") and p not in known and p not in seen:
                    seen.add(p)
                    found.append((p, os.path.getsize(p)))
    return sorted(found, key=lambda x: x[1])


def import_model(path, name=None):
    """Register a GGUF file you already have (the file is not copied or moved)."""
    p = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(p):
        raise RuntimeError("file not found: %s" % p)
    with open(p, "rb") as f:
        if f.read(4) != b"GGUF":
            raise RuntimeError("this is not a GGUF model file")
    base = os.path.basename(p)
    name = name or (base[:-5] if base.lower().endswith(".gguf") else base)
    rows = [m for m in L._meta() if m["name"] != name]
    rows.append({"name": name, "file": p, "size": os.path.getsize(p), "repo": "local-file", "imported": True})
    L._save_meta(rows)
    return name


def _start_verbose(name):
    L.start(name)
    MODEL_FILE.write_text(name)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else ""
    try:
        if cmd == "add" and len(a) in (2, 3):
            name = L.add(a[1])
            first = a[2:] == ["first"]
            use(name, first)
            print("Registered as provider 'local' (%s)." % ("tried first" if first else "used when cloud models are limited"))
            _start_verbose(name)
            print("Ready. Try: ava chat")
        elif cmd == "use" and len(a) in (2, 3):
            use(a[1], a[2:] == ["first"])
            _start_verbose(a[1])
        elif cmd == "scan":
            rows = find_models()
            if not rows:
                print("No unregistered .gguf files found. If your models are in phone storage, run once: termux-setup-storage")
                return 0
            for i, (p, sz) in enumerate(rows, 1):
                print("%2d) %.0f MB  %s" % (i, sz / L.MB, p))
            pick = input("Number to use (Enter = skip): ").strip()
            if pick.isdigit() and 1 <= int(pick) <= len(rows):
                name = import_model(rows[int(pick) - 1][0])
                use(name, a[1:] == ["first"])
                _start_verbose(name)
                print("Ready. Try: ava chat")
        elif cmd == "import" and len(a) in (2, 3, 4):
            first = a[-1] == "first"
            args = [x for x in a[1:] if x != "first"]
            name = import_model(args[0], args[1] if len(args) > 1 else None)
            use(name, first)
            _start_verbose(name)
            print("Ready. Try: ava chat")
        elif cmd == "list":
            for m in L._meta():
                print("%s  %.0f MB" % (m["name"], m["size"] / L.MB))
        elif cmd == "start" and len(a) == 2:
            _start_verbose(a[1])
        elif cmd == "stop":
            L.stop()
        elif cmd == "status":
            print("server:", "running" if _healthy() else "stopped")
            for m in L._meta():
                print("installed: %s  %.0f MB" % (m["name"], m["size"] / L.MB))
        elif cmd == "remove" and len(a) == 2:
            m = next((x for x in L._meta() if x["name"] == a[1]), None)
            if m and m.get("imported"):
                L._save_meta([x for x in L._meta() if x["name"] != a[1]])
                print("unregistered %s (your original file was NOT deleted)" % a[1])
            else:
                L.main(["remove", a[1]])
            cfg = config.load()
            cfg["providers"] = [p for p in cfg.get("providers", [])
                                if not (p.get("name") == "local" and p.get("model") == a[1])]
            config.save(cfg)
        else:
            print("ava-model add <huggingface link> [first] | scan | import <file.gguf> [name] [first] | "
                  "use <name> [first] | list | start <name> | stop | status | remove <name>")
            return 1
    except (RuntimeError, ValueError, OSError) as e:
        print("Error:", e)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Run the same command again to resume the download.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
