"""AVA's own crawler: follows the most promising links first, politely, within a time budget."""
import heapq
import itertools
import time
import urllib.error
import urllib.robotparser
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from urllib.parse import urlparse

from .. import localsearch
from . import browser, parser, rank, sources
from . import text as tx

DELAY = 1.0
NOT_PAGES = (".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".pdf", ".zip", ".gz", ".apk", ".exe",
             ".mp3", ".mp4", ".css", ".js", ".ico", ".woff", ".woff2")
AVOID = ("login", "signin", "signup", "register", "/cart", "checkout", "action=", "special:", "/search",
         "share?", "privacy", "cookie")
_robots = {}


def _web():
    from ..tools import web
    return web


def allowed(url):
    """robots.txt: a missing file allows, an unreachable server or a 5xx error does not."""
    p = urlparse(url)
    base = "%s://%s" % (p.scheme, p.netloc)
    if base not in _robots:
        rules = urllib.robotparser.RobotFileParser()
        try:
            rules.parse(_web()._fetch(base + "/robots.txt")[0].splitlines())
        except urllib.error.HTTPError as e:
            rules.parse([] if 400 <= e.code < 500 else ["User-agent: *", "Disallow: /"])
        except (OSError, ValueError):
            rules = None
        _robots[base] = rules
    return bool(_robots[base]) and _robots[base].can_fetch("AVA-agent", url)


def _get(url):
    try:
        if not allowed(url):
            return None
        body, final = _web()._fetch(url)
    except Exception:  # one bad site must never stop the search
        return None
    return body, final


def _score(anchor, url, words):
    text = tx.normalize(anchor + " " + urlparse(url).path.replace("-", " ").replace("_", " "))
    return sum(1 for w in words if tx.stem(w) in text)


def discover(query, seconds=25, max_pages=30):
    """Visit the web for this question and add what is found to AVA's index. -> pages added"""
    words = tx.terms(query)
    if not words:
        return 0
    end = time.time() + seconds
    order = itertools.count()
    from . import spider
    frontier = [(priority, next(order), 0, url, True) for priority, url in sources.starts(query)]
    frontier += [(1, next(order), 1, url, False) for url in spider.matching(words)]
    heapq.heapify(frontier)
    seen = {item[3] for item in frontier}
    last_visit, per_host, links_seen = {}, {}, []
    added = visited = 0
    pool = ThreadPoolExecutor(max_workers=6)
    running = {}
    try:
        while time.time() < end and visited < max_pages and (frontier or running):
            waiting = []
            while frontier and len(running) < 6 and visited + len(running) < max_pages:
                item = heapq.heappop(frontier)
                site = rank.host(item[3])
                busy = any(rank.host(u[3]) == site for u in running.values())
                if busy or time.time() - last_visit.get(site, 0) < DELAY:
                    waiting.append(item)
                    continue
                running[pool.submit(_get, item[3])] = item
            for item in waiting:
                heapq.heappush(frontier, item)
            if not running:
                time.sleep(0.2)
                continue
            done, _ = wait(list(running), timeout=0.5, return_when=FIRST_COMPLETED)
            for job in done:
                _, _, depth, url, start = running.pop(job)
                last_visit[rank.host(url)] = time.time()
                visited += 1
                got = job.result()
                if not got:
                    continue
                body, final = got
                items = parser.feed_items(body) if body.lstrip()[:5] in ("<?xml", "<rss ", "<feed") else []
                if items:
                    for title, link, summary in items:
                        added += localsearch.add_page(link, title, title + ". " + summary)
                        if _score(title, link, words) and link not in seen:
                            seen.add(link)
                            heapq.heappush(frontier, (1, next(order), 1, link, False))
                    continue
                title, content, links = parser.read(body, final)
                if len(content) < 200 and depth == 0 and "<script" in body and browser.binary():
                    shown = browser.render(final, max(5, int(end - time.time())))
                    if shown:
                        title, content, links = parser.read(shown, final)
                if len(content) < 60:
                    continue
                if start or rank.coverage(words, title, content) >= 0.5:
                    added += localsearch.add_page(final, title, content)
                if depth >= 2:
                    continue
                choices = []
                for anchor, link in links:
                    low = link.lower()
                    if link in seen or low.split("?")[0].endswith(NOT_PAGES) or any(a in low for a in AVOID):
                        continue
                    other = rank.host(link) != rank.host(final)
                    if other:
                        links_seen.append((rank.host(final), link))
                    points = _score(anchor, link, words)
                    # English article on the same subject, from a Bangla page
                    if "en.wikipedia.org/wiki/" in low and "bn.wikipedia.org" in final and depth == 0:
                        points += 1
                    if points:
                        choices.append((-points, not other, link))
                for points, _, link in sorted(choices)[:12]:
                    site = rank.host(link)
                    if per_host.get(site, 0) < 6:
                        per_host[site] = per_host.get(site, 0) + 1
                        seen.add(link)
                        heapq.heappush(frontier, (4 + depth + points / 10.0, next(order), depth + 1, link, False))
    finally:
        pool.shutdown(wait=False)
    if links_seen:
        c = localsearch._db()
        rank.ensure(c)
        c.executemany("insert or ignore into links(src_host,dst) values(?,?)", links_seen[:5000])
        c.commit()
        c.close()
    return added
