from .. import localsearch

NAME = "index"
TOOLSET = "web"
DESCRIPTION = (
    "AVA's own search engine over pages it has read or crawled (works offline, never rate-limited, Bengali ok). "
    'args: {"action": "find|add|crawl|feeds|feed_add|feed_update|stats", "query": "...", "url": "...", "pages": 20}. '
    "find = search the local index; add = read one page and index it; crawl = politely index one website "
    "(obeys robots.txt, 1 second between pages); feed_update = fetch news feeds into the index; stats = size. "
    "Use find first for things AVA may already know; use the web tool for fresh facts."
)


def _s(args, key):
    return str(args.get(key, "")).strip()


def check(args):
    if _s(args, "action") in ("find", "add", "crawl", "feeds", "feed_add", "feed_update", "stats"):
        return "safe", "own search index and public web pages"
    return "deny", "unknown index action"


def summarize(args):
    return "%s %s" % (_s(args, "action"), _s(args, "query") or _s(args, "url"))


def run(args, cwd=None):
    action = _s(args, "action")
    try:
        if action == "find":
            rows = localsearch.search(_s(args, "query"), 8)
            return "\n".join("%d. %s\n   %s\n   %s (saved %s)" % (i, t, u, s, f) for i, (u, t, s, f) in enumerate(rows, 1)) or "(nothing in the local index for this)"
        if action == "add":
            final, ok = localsearch.index_url(_s(args, "url"))
            return ("indexed: " + final) if ok else "ERROR: page had no text to index"
        if action == "crawl":
            n = localsearch.crawl(_s(args, "url"), max(1, min(int(_s(args, "pages") or 15), 60)), log=lambda m: None)
            return "crawled and indexed %d pages" % n
        if action == "feeds":
            return "\n".join(localsearch.feeds())
        if action == "feed_add":
            localsearch.feed_add(_s(args, "url"))
            return "feed added"
        if action == "feed_update":
            return "indexed %d feed items" % localsearch.feed_update(log=lambda m: None)
        if action == "stats":
            return localsearch.stats()
        return "ERROR: unknown action"
    except Exception as e:
        return "ERROR: %s: %s" % (type(e).__name__, e)
