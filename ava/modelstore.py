"""Hundreds of local models, listed live from Hugging Face.

    python -m ava.modelstore            browse, search and install
    python -m ava.modelstore refresh    fetch the list again

The list is not hand picked and not tested. Sizes are estimates from the model's name.
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request

from . import localllm
from .cronlib import HOME

CACHE = HOME / "model_store.json"
API = "https://huggingface.co/api/models?"
PAGE = 20
WANT = 500
SEARCHES = ("", "instruct", "0.5B", "135M", "270M", "350M", "360M", "600M", "1B", "1.5B", "1.7B",
            "coder", "chat", "smol", "qwen", "gemma", "llama", "lfm", "granite", "bangla")
PARAMS = re.compile(r"(?<![a-zA-Z0-9.])(\d+(?:\.\d+)?)([MB])(?![a-zA-Z0-9])", re.I)
SKIP = re.compile(r"embed|rerank|whisper|tts|audio|mmproj|-vl|vision|diffusion|flux|wan2|ocr|guard|asr|"
                  r"nsfw|uncensor|abliterat|erotic|porn", re.I)


def size_mb(repo):
    """Rough download size of the Q4 file, from the parameter count in the name. 0 = unknown."""
    found = PARAMS.search(repo.split("/")[-1])
    if not found:
        return 0
    millions = float(found.group(1)) * (1000 if found.group(2).upper() == "B" else 1)
    return int(millions * 0.65) if 30 <= millions <= 2000 else 0


def _get(search):
    query = {"filter": "gguf", "sort": "downloads", "direction": "-1", "limit": 100}
    if search:
        query["search"] = search
    req = urllib.request.Request(API + urllib.parse.urlencode(query), headers={"User-Agent": "ava"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode())


def fetch(get=_get, out=print):
    seen, rows, errors = set(), [], 0
    for search in SEARCHES:
        try:
            found = get(search)
        except (OSError, ValueError):
            errors += 1
            if errors >= 3 and not rows:
                break
            continue
        for item in found:
            repo = str(item.get("id") or item.get("modelId") or "")
            if repo in seen or "/" not in repo or SKIP.search(repo) or not size_mb(repo):
                continue
            seen.add(repo)
            rows.append([repo, size_mb(repo), int(item.get("downloads") or 0)])
        out("  খোঁজা হচ্ছে... পাওয়া গেছে %d" % len(rows))
        if len(rows) >= WANT:
            break
    rows.sort(key=lambda r: -r[2])
    if rows:
        HOME.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(rows))
    return rows


def load():
    try:
        if time.time() - CACHE.stat().st_mtime < 7 * 86400:
            return json.loads(CACHE.read_text())
    except (OSError, ValueError):
        pass
    return []


def browse(rows, ask=input, out=print, install=None):
    install = install or localllm.install_repo
    words, page = [], 0
    while True:
        shown = [r for r in rows if all(w in r[0].lower() for w in words)]
        pages = max(1, (len(shown) + PAGE - 1) // PAGE)
        page = max(0, min(page, pages - 1))
        out("\nমডেল %d টি | পৃষ্ঠা %d/%d%s" % (len(shown), page + 1, pages,
                                            " | খোঁজ: " + " ".join(words) if words else ""))
        for i in range(page * PAGE, min(len(shown), (page + 1) * PAGE)):
            repo, mb, _ = shown[i]
            out("%4d. ~%4d MB%s %s" % (i + 1, mb, " !" if mb > 800 else "  ", repo))
        out("নম্বর = ইনস্টল | n পরের | p আগের | নাম লিখে খোঁজ | a সব | q বের হন")
        try:
            pick = ask("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return 0
        if pick == "q":
            return 0
        if pick in ("n", ""):
            page += 1
        elif pick == "p":
            page -= 1
        elif pick == "a":
            words, page = [], 0
        elif pick.isdigit():
            if not 1 <= int(pick) <= len(shown):
                out("ওই নম্বর নেই।")
                continue
            repo, mb, _ = shown[int(pick) - 1]
            if mb > 800 and ask("এটা বড়, ফোনে ক্র্যাশ করতে পারে। তবু নেবেন? (y/N) ").strip().lower() != "y":
                continue
            localllm.stop()
            install(repo.split("/")[-1][:40], repo, "q4", out)
            return 0
        else:
            words, page = pick.split(), 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    rows = [] if a == ["refresh"] else load()
    if not rows:
        print("Hugging Face থেকে তালিকা আনছি...")
        rows = fetch()
    if not rows:
        print("তালিকা আনা গেল না। ইন্টারনেট দেখে আবার চেষ্টা করুন।")
        return 1
    return browse(rows)


if __name__ == "__main__":
    sys.exit(main())
