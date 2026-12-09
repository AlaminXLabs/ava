"""ava-model: download Hugging Face GGUF models and run them locally (llama.cpp)."""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import quote, urlparse

from .cronlib import HOME

HF = os.environ.get("AVA_HF_BASE", "https://huggingface.co")
DIR = HOME / "models"
META = DIR / "models.json"
PIDFILE = HOME / "local_server.pid"
PORT = 8081
PREFER = ("q4_k_m", "q4_k_s", "q4_0", "q5_k_m", "q3_k_m", "q5_k_s", "q8_0")
MB = 1024.0 * 1024.0


def _mem():
    out = {}
    try:
        for line in open("/proc/meminfo"):
            k, v = line.split(":", 1)
            out[k] = int(v.split()[0]) * 1024
    except (OSError, ValueError):
        pass
    return out.get("MemTotal", 0), out.get("MemAvailable", 0)


def _get(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=dict({"User-Agent": "ava-agent"}, **(headers or {})))
    return urllib.request.urlopen(req, timeout=timeout)


def parse_link(text):
    """Return (repo 'owner/name', filename or None, revision)."""
    t = text.strip()
    if "://" not in t:
        t = HF + "/" + t.replace("hf.co/", "").lstrip("/")
    parts = [p for p in urlparse(t).path.split("/") if p]
    if len(parts) < 2:
        raise ValueError("link must look like https://huggingface.co/owner/model")
    repo = parts[0] + "/" + parts[1]
    if len(parts) >= 5 and parts[2] in ("blob", "resolve"):
        return repo, "/".join(parts[4:]), parts[3]
    return repo, None, "main"


def list_ggufs(repo):
    try:
        with _get("%s/api/models/%s?blobs=true" % (HF, repo)) as r:
            data = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError("Hugging Face said HTTP %s (private or gated model?)" % e.code)
    rows = []
    for s in data.get("siblings", []):
        n = s.get("rfilename", "")
        low = n.lower()
        if low.endswith(".gguf") and "mmproj" not in low and "-of-" not in low:
            rows.append((n, int(s.get("size") or 0)))
    return sorted(rows, key=lambda x: x[1])


def recommend(rows, mem_total):
    limit = mem_total * 0.55 if mem_total else 2.5e9
    fits = [r for r in rows if 0 < r[1] <= limit]
    for tag in PREFER:
        for r in reversed(fits):
            if tag in r[0].lower():
                return r
    return fits[-1] if fits else None


def _bar(done, total, speed):
    width = 24
    frac = min(1.0, done / total) if total else 0
    fill = int(width * frac)
    eta = ""
    if total and speed > 0:
        s = int((total - done) / speed)
        eta = " ETA %dm%02ds" % (s // 60, s % 60)
    return "\r[%s%s] %3d%%  %.1f/%.1f MB  %.1f MB/s%s   " % (
        "#" * fill, "-" * (width - fill), int(frac * 100), done / MB,
        total / MB, speed / MB, eta)


def download(url, dest, expected=0, out=sys.stdout, tries=30):
    part = str(dest) + ".part"
    DIR.mkdir(parents=True, exist_ok=True)
    for attempt in range(tries):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        try:
            hdr = {"Range": "bytes=%d-" % have} if have else {}
            with _get(url, hdr, timeout=60) as r:
                if have and r.status != 206:
                    have = 0
                length = int(r.headers.get("Content-Length") or 0)
                total = (have + length) if length else expected
                mode = "ab" if have else "wb"
                t0, last, got = time.time(), 0, 0
                with open(part, mode) as f:
                    while True:
                        chunk = r.read(262144)
                        if not chunk:
                            break
                        f.write(chunk)
                        got += len(chunk)
                        if time.time() - last > 0.5:
                            last = time.time()
                            out.write(_bar(have + got, total, got / max(0.1, last - t0)))
                            out.flush()
                done = os.path.getsize(part)
                out.write(_bar(done, total or done, 0) + "\n")
            if total and done < total:
                raise IOError("connection dropped at %d of %d bytes" % (done, total))
            with open(part, "rb") as f:
                if f.read(4) != b"GGUF":
                    os.remove(part)
                    raise ValueError("not a GGUF file; this link is not a usable model")
            os.replace(part, str(dest))
            return
        except (IOError, urllib.error.URLError) as e:
            out.write("\n!! download interrupted (%s). Resuming in 5s (try %d/%d)\n" % (e, attempt + 1, tries))
            time.sleep(5)
    raise RuntimeError("download failed after %d tries" % tries)


def _meta():
    try:
        return json.loads(META.read_text())
    except (OSError, ValueError):
        return []


def _save_meta(rows):
    DIR.mkdir(parents=True, exist_ok=True)
    META.write_text(json.dumps(rows, indent=1))


def add(link, choice=None, out=sys.stdout, ask=input):
    repo, fname, rev = parse_link(link)
    total_ram, avail = _mem()
    if fname is None:
        rows = list_ggufs(repo)
        if not rows:
            raise RuntimeError("no single-file .gguf found in %s" % repo)
        rec = recommend(rows, total_ram)
        out.write("Files in %s (phone RAM %.1f GB):\n" % (repo, total_ram / 1e9))
        for i, (n, s) in enumerate(rows, 1):
            out.write("%2d) %-48s %8.0f MB%s\n" % (i, n[-48:], s / MB, "  <- recommended" if rec and n == rec[0] else ""))
        pick = choice if choice else ask("Number (Enter = recommended): ").strip()
        if pick:
            fname, size = rows[int(pick) - 1]
        elif rec:
            fname, size = rec
        else:
            raise RuntimeError("nothing fits this phone's RAM; pick a number manually")
    else:
        if not fname.lower().endswith(".gguf"):
            raise ValueError("this link is not a .gguf model file")
        size = dict(list_ggufs(repo)).get(fname, 0)
    free = shutil.disk_usage(str(HOME if HOME.exists() else HOME.parent)).free
    out.write("\nModel: %s\nDownload size: %.0f MB (free disk %.0f MB)\n" % (fname, size / MB, free / MB))
    if size and size * 1.1 > free:
        raise RuntimeError("not enough free storage")
    if size and avail and size > avail * 0.8:
        out.write("WARNING: model is large for free RAM (%.0f MB free); it may crash.\n" % (avail / MB))
    name = os.path.basename(fname)[:-5]
    dest = DIR / (name + ".gguf")
    url = "%s/%s/resolve/%s/%s" % (HF, repo, rev, quote(fname))
    download(url, dest, size, out)
    rows = [m for m in _meta() if m["name"] != name]
    rows.append({"name": name, "file": str(dest), "size": os.path.getsize(str(dest)), "repo": repo})
    _save_meta(rows)
    out.write("Installed: %s (%.0f MB)\n" % (name, os.path.getsize(str(dest)) / MB))
    return name


def start(name, out=sys.stdout):
    m = next((x for x in _meta() if x["name"] == name), None)
    if not m:
        raise RuntimeError("unknown model; see: ava-model list")
    stop(out)
    exe = shutil.which("llama-server")
    if not exe:
        raise RuntimeError("llama-server missing. Run: pkg install llama-cpp")
    log = open(str(HOME / "local_server.log"), "w")
    p = subprocess.Popen([exe, "-m", m["file"], "--host", "127.0.0.1", "--port", str(PORT),
                          "-c", "8192", "-t", "4"], stdout=log, stderr=log, start_new_session=True)
    PIDFILE.write_text(str(p.pid))
    for i in range(120):
        if p.poll() is not None:
            raise RuntimeError("server exited; see %s" % (HOME / "local_server.log"))
        try:
            with _get("http://127.0.0.1:%d/health" % PORT, timeout=2) as r:
                if r.status == 200:
                    out.write("\nLocal model ready: http://127.0.0.1:%d/v1\n" % PORT)
                    return
        except (urllib.error.URLError, OSError):
            pass
        out.write("\rloading model into RAM... %ds " % i)
        out.flush()
        time.sleep(1)
    raise RuntimeError("model did not become ready in 120s")


def stop(out=sys.stdout):
    try:
        os.killpg(int(PIDFILE.read_text()), signal.SIGTERM)
        out.write("local model stopped\n")
    except (OSError, ValueError):
        pass
    try:
        PIDFILE.unlink()
    except OSError:
        pass


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(a) == 2 and a[0] == "add":
            add(a[1])
        elif a[:1] == ["list"]:
            for m in _meta():
                print("%s  %.0f MB" % (m["name"], m["size"] / MB))
        elif len(a) == 2 and a[0] == "start":
            start(a[1])
        elif a[:1] == ["stop"]:
            stop()
        elif len(a) == 2 and a[0] == "remove":
            rows = _meta()
            for m in rows:
                if m["name"] == a[1] and os.path.exists(m["file"]):
                    os.remove(m["file"])
            _save_meta([m for m in rows if m["name"] != a[1]])
            print("removed", a[1])
        else:
            print("ava-model add <huggingface link> | list | start <name> | stop | remove <name>")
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
