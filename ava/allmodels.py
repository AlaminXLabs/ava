"""See every model of the Ollama library and the GGUF models of ModelScope, then install one.

Run:  cd ~/ava && python -m ava.allmodels
"""
import re
import sys
import urllib.parse
import urllib.request

from . import moremodels

LIBRARY = "https://ollama.com/library?sort=popular"
SCOPE_LIST = "https://modelscope.cn/openapi/v1/models?"
PAGE = 20


def ollama_names():
    request = urllib.request.Request(LIBRARY, headers={"User-Agent": "Mozilla/5.0 ava"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        text = reply.read().decode("utf-8", "replace")
    return list(dict.fromkeys(re.findall(r'href="/library/([a-z0-9][a-z0-9._-]*)"', text)))


def scope_page(page, search="gguf"):
    """-> (list of (id, downloads), total)"""
    query = urllib.parse.urlencode({"search": search, "sort": "downloads",
                                    "page_number": page, "page_size": PAGE})
    data = moremodels.get_json(SCOPE_LIST + query).get("data") or {}
    rows = [(m.get("id", ""), m.get("downloads", 0)) for m in data.get("models") or []]
    return rows, data.get("total_count", 0)


def choose(fetch_page):
    """Show one page at a time. -> the chosen name, or None"""
    page = 1
    while True:
        rows, total = fetch_page(page)
        if not rows and page > 1:
            page -= 1
            continue
        if not rows:
            print("Nothing found.")
            return None
        first = (page - 1) * PAGE
        for number, (name, extra) in enumerate(rows, first + 1):
            print("%4d) %s %s" % (number, name, extra))
        print("Total: %s. Enter = next page, b = back, q = quit, or type a number" % total)
        answer = input("> ").strip().lower()
        if answer == "q":
            return None
        if answer == "b":
            page = max(1, page - 1)
        elif answer.isdigit() and 0 < int(answer) - first <= len(rows):
            return rows[int(answer) - first - 1][0]
        elif not answer:
            page += 1 if first + len(rows) < total else 0


def from_library():
    names = ollama_names()
    name = choose(lambda p: ([(n, "") for n in names[(p - 1) * PAGE:p * PAGE]], len(names)))
    if not name:
        return
    print("Phone size models are usually under 1b, for example 270m, 360m, 0.5b, 0.6b.")
    tag = input("Size tag for %s (see ollama.com/library/%s): " % (name, name)).strip()
    if tag:
        moremodels.use(moremodels.from_ollama(name + ":" + tag))


def from_scope():
    word = input("Search word (Enter = all GGUF): ").strip()
    repo = choose(lambda p: scope_page(p, (word + " gguf").strip() if word else "gguf"))
    if not repo:
        return
    files = moremodels.scope_files(repo)[:30]
    if not files:
        return print("No single-file GGUF model there.")
    for number, f in enumerate(files, 1):
        print("%2d) %s  %d MB" % (number, f["Path"], f["Size"] // 1000000))
    pick = input("Number: ").strip()
    if pick.isdigit() and 0 < int(pick) <= len(files):
        f = files[int(pick) - 1]
        url = moremodels.SCOPE + "/models/%s/resolve/master/%s" % (repo, urllib.parse.quote(f["Path"]))
        moremodels.use(moremodels.fetch(url, f["Path"].split("/")[-1], f["Size"], f.get("Sha256")))


def main():
    print("1) All Ollama library models\n2) ModelScope GGUF models\n3) Exit")
    choice = input("Choose: ").strip()
    try:
        if choice == "1":
            from_library()
        elif choice == "2":
            from_scope()
    except (OSError, ValueError, KeyError) as error:
        print("Failed:", error)


if __name__ == "__main__":
    sys.exit(main())
