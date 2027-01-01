"""Install local models from two more places: the Ollama library and ModelScope.

Run:  cd ~/ava && python -m ava.moremodels
"""
import hashlib
import json
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request

from . import localllm

OLLAMA = "https://registry.ollama.ai/v2/library/%s"
SCOPE = "https://modelscope.cn"
SMALL = ("qwen3:0.6b", "gemma3:270m", "smollm2:360m", "qwen2.5:0.5b", "qwen2.5-coder:0.5b")


def get_json(url, accept="application/json"):
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "ava"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        return json.loads(reply.read().decode())


def fetch(url, name, size, sha256, tell=print):
    """Download with resume and check. -> path"""
    localllm.DIR.mkdir(parents=True, exist_ok=True)
    target, part = localllm.DIR / name, localllm.DIR / (name + ".part")
    if target.is_file():
        return target
    done = part.stat().st_size if part.is_file() else 0
    if size and shutil.disk_usage(str(localllm.DIR)).free < size - done + 500000000:
        raise ValueError("not enough free storage")
    if not size or done < size:
        headers = {"User-Agent": "ava"}
        if done:
            headers["Range"] = "bytes=%d-" % done
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as reply:
            if reply.status != 206:
                done = 0
            shown = 0.0
            with open(str(part), "ab" if done else "wb") as out:
                for chunk in iter(lambda: reply.read(1 << 18), b""):
                    out.write(chunk)
                    done += len(chunk)
                    if time.time() - shown > 2:
                        shown = time.time()
                        tell("  %d of %d MB" % (done // 1000000, size // 1000000))
    if size and part.stat().st_size < size:
        raise ValueError("download stopped early; run again to continue")
    if sha256:
        digest = hashlib.sha256()
        with open(str(part), "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                digest.update(chunk)
        if digest.hexdigest() != sha256.lower():
            part.unlink()
            raise ValueError("file arrived damaged; run again")
    part.rename(target)
    return target


def from_ollama(spec, tell=print):
    name, _, tag = spec.strip().lower().partition(":")
    tag = tag or "latest"
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", name) or not re.fullmatch(r"[a-z0-9._-]+", tag):
        raise ValueError("write it like qwen3:0.6b")
    base = OLLAMA % name
    manifest = get_json(base + "/manifests/" + tag, "application/vnd.docker.distribution.manifest.v2+json")
    layer = next((l for l in manifest.get("layers", [])
                  if l.get("mediaType") == "application/vnd.ollama.image.model"), None)
    if not layer:
        raise ValueError("this entry has no model file")
    return fetch(base + "/blobs/" + layer["digest"], "ollama-%s-%s.gguf" % (name, tag),
                 layer.get("size", 0), layer["digest"].split(":")[-1], tell)


def scope_files(repo):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise ValueError("write it like owner/name")
    data = get_json(SCOPE + "/api/v1/models/%s/repo/files?Recursive=true" % repo)
    files = (data.get("Data") or {}).get("Files") or []
    return sorted((f for f in files if f.get("Type") == "blob" and f.get("Path", "").endswith(".gguf")
                   and "mmproj" not in f["Path"] and "-of-" not in f["Path"]),
                  key=lambda f: f.get("Size", 0))


def use(path):
    with open(str(path), "rb") as f:
        if f.read(4) != b"GGUF":
            raise ValueError("this is not a GGUF model file")
    localllm.save(file=path.name, title=path.stem, flags=None)
    print("Downloaded. Now finding settings that work on this phone...")
    from . import local_fix
    proc = None
    for flags in local_fix.settings(local_fix.output(["llama-server", "--help"])[1]):
        localllm.stop()
        proc, result = local_fix.serve(path, flags)
        print(" ", result)
        if proc:
            local_fix.keep(path, flags, proc)
            return print("MODEL RUNNING:", path.stem)
    print("Downloaded but it does not run here:\n" + local_fix.tail(10))


def main():
    print("1) Ollama library\n2) ModelScope\n3) Exit")
    choice = input("Choose: ").strip()
    try:
        if choice == "1":
            print("Small models: " + ", ".join(SMALL))
            spec = input("Model name:tag: ").strip()
            if spec:
                use(from_ollama(spec))
        elif choice == "2":
            repo = input("Repo (owner/name, for example unsloth/Qwen3-0.6B-GGUF): ").strip()
            files = scope_files(repo)[:30]
            if not files:
                return print("No single-file GGUF model there.")
            for number, f in enumerate(files, 1):
                print("%2d) %s  %d MB" % (number, f["Path"], f["Size"] // 1000000))
            pick = input("Number: ").strip()
            if pick.isdigit() and 1 <= int(pick) <= len(files):
                f = files[int(pick) - 1]
                url = SCOPE + "/models/%s/resolve/master/%s" % (repo, urllib.parse.quote(f["Path"]))
                use(fetch(url, f["Path"].split("/")[-1], f["Size"], f.get("Sha256")))
    except (OSError, ValueError, KeyError) as error:
        print("Failed:", error)


if __name__ == "__main__":
    sys.exit(main())
