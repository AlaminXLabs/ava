"""Free GGUF models from Hugging Face: clean pages, sizes, live install progress."""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

from . import localllm

# title, repository, parameters in billions
BUILTIN = (
    ("SmolLM2 135M", "bartowski/SmolLM2-135M-Instruct-GGUF", 0.135),
    ("Gemma 3 270M", "unsloth/gemma-3-270m-it-GGUF", 0.27),
    ("SmolLM2 360M", "bartowski/SmolLM2-360M-Instruct-GGUF", 0.36),
    ("Qwen3 0.6B (Bangla)", "unsloth/Qwen3-0.6B-GGUF", 0.6),
    ("LFM2.5 1.2B Thinking", "LiquidAI/LFM2.5-1.2B-Thinking-GGUF", 1.2),
    ("Qwen2.5 Coder 1.5B (code)", "bartowski/Qwen2.5-Coder-1.5B-Instruct-GGUF", 1.5),
    ("Qwen3 1.7B (Bangla)", "unsloth/Qwen3-1.7B-GGUF", 1.7),
    ("Qwen3 4B", "unsloth/Qwen3-4B-GGUF", 4.0),
    ("Qwen2.5 Coder 7B (code)", "bartowski/Qwen2.5-Coder-7B-Instruct-GGUF", 7.6),
    ("Qwen3 8B", "unsloth/Qwen3-8B-GGUF", 8.2),
)
API = "https://huggingface.co/api/models?"
PER_PAGE = 8
_more = {"next": "", "error": ""}


def estimate(billions):
    """-> (download MB, RAM MB needed) for a 4-bit file."""
    size = int(billions * 620 + 20)
    return size, int(size * 1.2 + 500)


def device():
    """-> (total RAM MB, free storage MB)"""
    ram = 0
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    ram = int(line.split()[1]) // 1024
    except OSError:
        pass
    localllm.DIR.mkdir(parents=True, exist_ok=True)
    return ram, shutil.disk_usage(str(localllm.DIR)).free // 1000000


def fits(billions, ram, disk):
    if billions is None:
        return False
    size, need = estimate(billions)
    return need <= ram * 0.55 and size + 500 <= disk


def _params(row):
    total = (row.get("gguf") or {}).get("total")
    if total:
        return total / 1e9
    found = re.search(r"(?i)(?<![a-z0-9.])(\d+(?:\.\d+)?)\s*([bm])(?![a-z])", row.get("id", "").split("/")[-1])
    if not found:
        return None
    return float(found.group(1)) / (1000.0 if found.group(2).lower() == "m" else 1.0)


def _fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "AVA"})
    with urllib.request.urlopen(request, timeout=30) as r:
        link = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("Link") or "")
        return json.loads(r.read().decode()), link.group(1) if link else ""


def _rows(data):
    out = []
    for row in data if isinstance(data, list) else []:
        repo = str(row.get("id", ""))
        if repo and not row.get("gated"):
            out.append((repo.split("/")[-1].replace("-GGUF", "").replace("-gguf", ""), repo, _params(row)))
    return out


def online(search="", limit=500):
    """Free GGUF models on Hugging Face, most downloaded first. Empty if it cannot be reached."""
    base = [("filter", "gguf"), ("sort", "downloads"), ("direction", "-1"), ("limit", str(limit))]
    if search:
        base.append(("search", search))
    extra = [("expand[]", "gguf"), ("expand[]", "gated"), ("expand[]", "downloads")]
    for query in (base + extra, base):  # the plain form works if the detailed one is refused
        try:
            data, _more["next"] = _fetch(API + urllib.parse.urlencode(query))
            _more["error"] = ""
            return _rows(data)
        except (OSError, ValueError) as e:
            _more["error"] = "%s %s" % (type(e).__name__, str(e)[:80])
    return []


def more():
    """The next batch from Hugging Face."""
    if not _more["next"].startswith("https://huggingface.co/"):
        return []
    try:
        data, _more["next"] = _fetch(_more["next"])
        return _rows(data)
    except (OSError, ValueError) as e:
        _more["error"] = "%s %s" % (type(e).__name__, str(e)[:80])
        return []


def merge(*lists):
    """No repeats; smallest first; unknown sizes at the end."""
    seen, out = set(), []
    for rows in lists:
        for r in rows:
            if r[1] not in seen:
                seen.add(r[1])
                out.append(r)
    return sorted(out, key=lambda r: (r[2] is None, r[2] or 0, r[0].lower()))


def catalog(search=""):
    found = online(search)
    return merge([r for r in BUILTIN if search.lower() in (r[0] + r[1]).lower()], found)


def table(rows, lang="bn", start=0, best=None):
    ram, disk = device()
    if best is None:
        best = set(r[1] for r in [r for r in rows if fits(r[2], ram, disk)][-3:])
    bn = lang == "bn"
    lines = []
    for i, (title, repo, billions) in enumerate(rows, start + 1):
        lines.append("%2d) %s" % (i, title[:34]))
        if billions is None:
            lines.append("    " + ("সাইজ: বাছলে দেখাবে" if bn else "size: shown when picked"))
            continue
        size, need = estimate(billions)
        if repo in best:
            note = "প্রস্তাবিত" if bn else "recommended"
        elif fits(billions, ram, disk):
            note = "চলবে" if bn else "ok"
        else:
            note = "ভারী" if bn else "too heavy"
        lines.append("    ~%d MB | RAM %.1fG | %s" % (size, need / 1024.0, note))
    return "\n".join(lines)


def clear():
    if sys.stdout.isatty():
        sys.stdout.write("\033[2J\033[3J\033[H")
        sys.stdout.flush()


def _bar(done, total, tail=""):
    percent = min(100, done * 100 // max(total, 1))
    text = "[%s%s] %3d%% %s" % ("#" * (percent // 10), "-" * (10 - percent // 10), percent, tail)
    sys.stdout.write("\r\033[K" + text)
    sys.stdout.flush()


def _download(repo, info, part, bn):
    size = info["size"]
    done = part.stat().st_size if part.is_file() else 0
    request = urllib.request.Request(
        "https://huggingface.co/%s/resolve/main/%s" % (repo, urllib.parse.quote(info["path"])),
        headers={"Range": "bytes=%d-" % done, "User-Agent": "AVA"} if done else {"User-Agent": "AVA"})
    with urllib.request.urlopen(request, timeout=60) as r:
        if r.status != 206:
            done = 0
        began, got, shown = time.time(), 0, 0.0
        with open(str(part), "ab" if done else "wb") as out:
            while True:
                chunk = r.read(1 << 18)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                got += len(chunk)
                if time.time() - shown > 0.4 or done >= size:
                    shown = time.time()
                    speed = got / max(shown - began, 0.1)
                    left = int((size - done) / max(speed, 1))
                    _bar(done, size, "%d/%dMB" % (done // 1000000, size // 1000000))
                    sys.stdout.write("\n\033[K      %.1f MB/s | %s %dm %02ds\033[1A" % (
                        speed / 1e6, "বাকি" if bn else "left", left // 60, left % 60))
                    sys.stdout.flush()
    print("\n")
    if done < size:
        raise OSError("download stopped early")


def _verify(part, want):
    digest, done, size = hashlib.sha256(), 0, part.stat().st_size
    with open(str(part), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            digest.update(chunk)
            done += len(chunk)
            _bar(done, size)
    print()
    return not want or digest.hexdigest() == want


def runtime(tell=print):
    """llama.cpp is needed to run a model."""
    if shutil.which("llama-server"):
        return True
    if not shutil.which("pkg"):
        tell("llama-server not found. Install llama.cpp first.")
        return False
    tell("Installing llama.cpp ...")
    subprocess.call(["pkg", "install", "-y", "llama-cpp"])
    return bool(shutil.which("llama-server"))


def _start(bn):
    result = []
    worker = threading.Thread(target=lambda: result.append(localllm.start()), daemon=True)
    worker.start()
    began = time.time()
    while worker.is_alive():
        sys.stdout.write("\r\033[K      %s %d s" % ("অপেক্ষা করুন..." if bn else "please wait...",
                                                    int(time.time() - began)))
        sys.stdout.flush()
        worker.join(1)
    print()
    return bool(result and result[0])


def install(row, lang="bn"):
    bn = lang == "bn"
    title, repo, billions = row
    clear()
    print("== %s ==\n%s\n" % (title, "মডেলের তথ্য আনা হচ্ছে..." if bn else "Reading model details..."))
    try:
        info = localllm._find(repo, "q4")
        size = info["size"]
        ram, disk = device()
        need = int(size / 1e6 * 1.2 + 500)
        print("%s: %d MB\nRAM: %.1f GB (%s %.1f GB)\n%s: %.1f GB" % (
            "ডাউনলোড" if bn else "Download", size // 1000000, need / 1024.0,
            "ফোনে" if bn else "device", ram / 1024.0, "খালি জায়গা" if bn else "Free", disk / 1000.0))
        if need > ram * 0.55:
            print("\n" + ("সতর্কতা: এই ফোনে খুব ধীর বা না-ও চলতে পারে।" if bn else
                          "Warning: may be very slow or fail on this device."))
        if size // 1000000 + 500 > disk:
            print("Not enough storage")
            return False
        if input("\n" + ("ইনস্টল করব? (y/N): " if bn else "Install? (y/N): ")).strip().lower() != "y":
            return False
        print("\n[1/4] " + ("ইঞ্জিন প্রস্তুত করা" if bn else "Preparing the engine"))
        if not runtime():
            return False
        localllm.DIR.mkdir(parents=True, exist_ok=True)
        name = info["path"].split("/")[-1]
        target, part = localllm.DIR / name, localllm.DIR / (name + ".part")
        if not target.is_file():
            print("[2/4] " + ("ডাউনলোড" if bn else "Downloading"))
            _download(repo, info, part, bn)
            print("[3/4] " + ("ফাইল যাচাই" if bn else "Checking the file"))
            if not _verify(part, (info.get("lfs") or {}).get("oid")):
                part.unlink()
                print("Bad file, try again")
                return False
            part.rename(target)
        else:
            print("[2/4] [3/4] " + ("আগেই ডাউনলোড আছে" if bn else "Already downloaded"))
        localllm.save(file=name, title=title)
        print("[4/4] " + ("সেটআপ ও চালু করা" if bn else "Setting up and starting"))
        if _start(bn):
            print("\n" + ("%s চালু হয়েছে, এখন ব্যবহার করা যাবে।" if bn else "%s is running and ready.") % title)
            return True
        print("Did not start: see ~/.ava/models/server.log")
    except (OSError, ValueError, KeyError) as e:
        print("\n%s: %s\n%s" % ("হয়নি" if bn else "Failed", str(e)[:200],
                                "আবার বাছলে যেখানে থেমেছে সেখান থেকে নামবে।" if bn else
                                "Pick it again to continue where it stopped."))
    return False


def browse(title, rows, lang, can_grow=False):
    """One screen per page."""
    bn, page = lang == "bn", 0
    while True:
        pages = max(1, (len(rows) + PER_PAGE - 1) // PER_PAGE)
        page = max(0, min(page, pages - 1))
        shown = rows[page * PER_PAGE:(page + 1) * PER_PAGE]
        ram, disk = device()
        best = set(r[1] for r in [r for r in merge(BUILTIN) if fits(r[2], ram, disk)][-3:])
        clear()
        print("== %s ==\n%s %d/%d | %d %s\n" % (title, "পাতা" if bn else "page", page + 1, pages,
                                              len(rows), "টি মডেল" if bn else "models"))
        print(table(shown, lang, page * PER_PAGE, best) or ("কিছু নেই" if bn else "nothing"))
        print("\n" + ("নম্বর=বাছাই  n=পরের  p=আগের  0=ফিরুন" if bn else "number=pick  n=next  p=back  0=menu"))
        if can_grow and _more["next"]:
            print("m=" + ("Hugging Face থেকে আরও আনুন" if bn else "load more from Hugging Face"))
        pick = input("> ").strip().lower()
        if pick in ("0", ""):
            return
        if pick == "n":
            page += 1
        elif pick == "p":
            page -= 1
        elif pick == "m" and can_grow:
            print("আনা হচ্ছে..." if bn else "loading...")
            rows, page = merge(rows, more()), 0
        elif pick.isdigit() and 1 <= int(pick) <= len(rows):
            install(rows[int(pick) - 1], lang)
            input("\n" + ("Enter চাপুন..." if bn else "Press Enter..."))


def menu(lang="bn"):
    bn = lang == "bn"
    cache = None
    groups = (("খুব ছোট (500MB পর্যন্ত)", "Very small (up to 500MB)", 0, 500),
              ("ছোট (500MB-1.5GB)", "Small (500MB-1.5GB)", 500, 1500),
              ("মাঝারি (1.5-4GB)", "Medium (1.5-4GB)", 1500, 4000),
              ("বড় (4GB+)", "Large (4GB+)", 4000, 10 ** 9))
    while True:
        ram, disk = device()
        clear()
        print("== %s ==\nRAM %.1f GB | %s %.1f GB\n" % ("লোকাল মডেল" if bn else "Local models", ram / 1024.0,
                                                    "খালি" if bn else "free", disk / 1000.0))
        print("1) " + ("এই ফোনের জন্য প্রস্তাবিত" if bn else "Recommended for this device"))
        for i, g in enumerate(groups, 2):
            print("%d) %s" % (i, g[0] if bn else g[1]))
        print("6) " + ("সব মডেল (ছোট থেকে বড়)" if bn else "All models (small to large)"))
        print("7) " + ("নাম লিখে খুঁজুন" if bn else "Search by name"))
        print("0) " + ("বের হন" if bn else "Exit"))
        pick = input("> ").strip()
        if pick in ("0", ""):
            return
        if pick == "7":
            word = input("Name: ").strip()
            if word:
                print("খোঁজা হচ্ছে..." if bn else "searching...")
                browse(word, catalog(word), lang, True)
            continue
        if pick not in ("1", "2", "3", "4", "5", "6"):
            continue
        if cache is None:
            print("Hugging Face থেকে তালিকা আনা হচ্ছে..." if bn else "Loading the list from Hugging Face...")
            found = online()
            cache = merge(BUILTIN, found)
            if not found:
                print(("Hugging Face থেকে আনা যায়নি, ভেতরের তালিকা দেখাচ্ছে: " if bn else
                       "Could not load from Hugging Face, showing the built-in list: ") + _more["error"])
                input("Enter...")
        if pick == "1":
            rows = [r for r in cache if fits(r[2], ram, disk) and r[2] >= 0.5]
            rows.sort(key=lambda r: (r not in BUILTIN, -r[2]))
            browse("প্রস্তাবিত" if bn else "Recommended", rows, lang)
        elif pick == "6":
            browse("সব মডেল" if bn else "All models", cache, lang, True)
            cache = None
        else:
            g = groups[int(pick) - 2]
            rows = [r for r in cache if r[2] is not None and g[2] <= estimate(r[2])[0] < g[3]]
            browse(g[0] if bn else g[1], rows, lang)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    lang = "bn" if "bn" in a else "en"
    try:
        menu(lang)
    except (KeyboardInterrupt, EOFError):
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
