from .. import localsearch

NAME = "index"
TOOLSET = "web"
DESCRIPTION = (
    "AVA's independent search engine. It searches only AVA's SQLite index; it does not call external search engines. "
    'args: {"action":"find|fetch|add|refresh|remove|crawl|feeds|feed_add|feed_update|stats|extract|knowledge|duplicates|github_push|github_pull", '
    '"query":"...", "url":"...", "pages":20, "repo":"owner/name"}. '
    "add fetches one page and stores extracted text; crawl politely follows same-site links and sitemaps while obeying robots.txt; "
    "find searches the local index; github_push/pull back up or restore indexed text. Feeds are user-added only."
)


def _s(args, key):
    return str(args.get(key, "")).strip()


def check(args):
    action = _s(args, "action")
    if action in ("find", "fetch", "add", "refresh", "crawl", "feeds", "feed_add", "feed_update", "stats", "github_pull", "extract", "knowledge", "duplicates"):
        return "safe", "own search index, public pages, or configured knowledge backup"
    if action == "remove":
        return "ask", "permanently removes the selected URL and its extracted knowledge from the local index"
    if action == "github_push":
        return "ask", "uploads indexed web content to the selected GitHub repository"
    return "deny", "unknown index action"


def summarize(args):
    return "%s %s" % (_s(args, "action"), _s(args, "query") or _s(args, "url") or _s(args, "repo"))


def run(args, cwd=None):
    action = _s(args, "action")
    try:
        if action == "find":
            rows = localsearch.search(_s(args, "query"), 8)
            return "\n".join("%d. %s\n   %s\n   %s (saved %s)" % (i, t, u, s, f) for i, (u, t, s, f) in enumerate(rows, 1)) or "(nothing indexed yet; use add or crawl on a permitted website)"
        if action == "fetch":
            from .. import smartfetch
            result = smartfetch.fetch(_s(args, "url"), save=str(args.get("save", "false")).lower() in ("1", "true", "yes"))
            return "URL: %s\nTITLE: %s\nSAVED: %s\n\n%s" % (result["url"], result["title"], result["saved"], result["text"])
        if action == "duplicates":
            rows = localsearch.duplicates(30)
            return "\n\n".join("%d copies:\n%s" % (count, urls) for _, count, urls in rows) or "no identical-content duplicates found"
        if action == "add":
            final, ok, title, text = localsearch.index_url(_s(args, "url"))
            return ("indexed extracted text: " + final) if ok else "page already indexed or had no text: " + final
        if action == "refresh":
            result = localsearch.refresh_url(_s(args, "url"))
            return ("updated " if result["changed"] else "unchanged ") + result["url"]
        if action == "remove":
            return "removed from local index" if localsearch.remove_page(_s(args, "url")) else "URL not found in local index"
        if action == "crawl":
            n = localsearch.crawl(_s(args, "url"), max(1, min(int(_s(args, "pages") or 15), 100)), log=lambda m: None)
            return "crawled and indexed %d new pages; %s" % (n, localsearch.stats())
        if action == "feeds": return "\n".join(localsearch.feeds()) or "(no feeds configured; no default search-provider feeds)"
        if action == "feed_add":
            localsearch.feed_add(_s(args, "url")); return "user-provided RSS/Atom feed added"
        if action == "feed_update": return "indexed %d new feed items" % localsearch.feed_update(log=lambda m: None)
        if action == "stats": return localsearch.stats()
        if action == "extract":
            from .. import knowledge_extractor
            result = knowledge_extractor.extract(url=_s(args, "url") or None,
                query=_s(args, "query") or None, limit=int(_s(args, "pages") or 100))
            return "extracted %d new knowledge items from %d pages; %d total" % (result["added"], result["sources"], result["total"])
        if action == "knowledge":
            from .. import knowledge_extractor
            rows = knowledge_extractor.search(_s(args, "query"), 10)
            return "\n".join("- %s\n  Source: %s" % (sentence, url) for sentence,url,_ in rows) or "(no extracted knowledge; use extract first)"
        if action == "github_push": return localsearch.github_push(_s(args, "repo"))
        if action == "github_pull": return localsearch.github_pull(_s(args, "repo"))
        return "ERROR: unknown action"
    except Exception as e:
        return "ERROR: %s: %s" % (type(e).__name__, e)
