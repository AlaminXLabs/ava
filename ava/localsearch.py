"""AVA's own search engine: a local index of pages AVA has read or crawled (SQLite)."""
import json
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.robotparser
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse

from .cronlib import HOME

DB = HOME / "search.db"
FEEDS = HOME / "feeds.json"
DEFAULT_FEEDS = ["https://news.google.com/rss?hl=bn&gl=BD&ceid=BD:bn",
                 "https://news.google.com/rss?hl=en&gl=BD&ceid=BD:en"]


def _db():
    HOME.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB))
    row = c.execute("select sql from sqlite_master where name='idx'").fetchone()
    if not row:
        try:
            c.execute("create virtual table idx using fts5(url unindexed, title, body, fetched unindexed, tokenize='trigram')")
        except sqlite3.OperationalError:
            c.execute("create table idx(url text, title text, body text, fetched text)")
    return c


def _is_fts(c):
    row = c.execute("select sql from sqlite_master where name='idx'").fetchone()
    return bool(row and "VIRTUAL" in row[0].upper())


def add_page(url, title, body):
    body = re.sub(r"\s+", " ", body or "").strip()[:60000]
    if not body and not title:
        return False
    c = _db()
    c.execute("delete from idx where url=?", (url,))
    c.execute("insert into idx(url,title,body,fetched) values (?,?,?,?)",
              (url, (title or url)[:300], body, time.strftime("%Y-%m-%d %H:%M")))
    c.commit()
    c.close()
    return True


def _snippet(body, terms):
    low = body.lower()
    for t in terms:
        i = low.find(t.lower())
        if i >= 0:
            a = max(0, i - 70)
            return ("..." if a else "") + body[a:i + 110].replace("\n", " ") + "..."
    return body[:150]


def search(query, limit=8):
    terms = [t for t in re.findall(r"[^\s\"']+", query)]
    if not terms:
        return []
    c = _db()
    try:
        if _is_fts(c) and all(len(t) >= 3 for t in terms):
            q = " AND ".join('"%s"' % t.replace('"', '""') for t in terms)
            rows = c.execute("select url,title,snippet(idx,2,'[',']','...',14),fetched from idx "
                             "where idx match ? order by bm25(idx) limit ?", (q, limit)).fetchall()
            return rows
        cond = " AND ".join("(lower(body) like ? or lower(title) like ?)" for _ in terms)
        args = []
        for t in terms:
            args += ["%" + t.lower() + "%"] * 2
        rows = c.execute("select url,title,body,fetched from idx where " + cond + " order by fetched desc limit ?",
                         args + [limit]).fetchall()
        return [(u, t, _snippet(b, terms), f) for u, t, b, f in rows]
    finally:
        c.close()


def stats():
    c = _db()
    n = c.execute("select count(*) from idx").fetchone()[0]
    last = c.execute("select max(fetched) from idx").fetchone()[0]
    mode = "fast full-text (FTS5)" if _is_fts(c) else "basic text match"
    c.close()
    return "%d pages indexed, last added %s, search mode: %s" % (n, last or "never", mode)


def _web():
    from .tools import web
    return web


def index_url(url):
    web = _web()
    body, final = web._fetch(url)
    text, _ = web._page_text(body, final)
    m = re.match(r"TITLE: (.*)\n", text)
    ok = add_page(final, m.group(1) if m else final, text)
    return final, ok


def crawl(start, max_pages=20, log=print):
    """Polite crawl of one website (obeys robots.txt, 1 second between pages)."""
    web = _web()
    host = urlparse(start).netloc
    rp = urllib.robotparser.RobotFileParser()
    try:
        body, _ = web._fetch(urljoin(start, "/robots.txt"))
        rp.parse(body.splitlines())
    except (urllib.error.URLError, OSError, ValueError):
        rp = None
    queue, seen, done = [start], {start}, 0
    while queue and done < max_pages:
        url = queue.pop(0)
        if rp and not rp.can_fetch("AVA-agent", url):
            continue
        try:
            body, final = web._fetch(url)
            text, links = web._page_text(body, final)
        except (urllib.error.URLError, OSError, ValueError) as e:
            log("skip %s (%s)" % (url, str(e)[:60]))
            continue
        m = re.match(r"TITLE: (.*)\n", text)
        if add_page(final, m.group(1) if m else final, text):
            done += 1
            log("[%d/%d] %s" % (done, max_pages, final))
        for _, link in links:
            link = link.split("#")[0]
            if urlparse(link).netloc == host and link not in seen:
                seen.add(link)
                queue.append(link)
        time.sleep(1)
    return done


def feeds():
    try:
        return json.loads(FEEDS.read_text())
    except (OSError, ValueError):
        return list(DEFAULT_FEEDS)


def feed_add(url):
    rows = feeds()
    if url not in rows:
        rows.append(url)
    FEEDS.write_text(json.dumps(rows, indent=1))


def feed_update(log=print):
    web = _web()
    total = 0
    for url in feeds():
        try:
            body, _ = web._fetch(url)
            root = ET.fromstring(body)
        except (urllib.error.URLError, OSError, ValueError, ET.ParseError) as e:
            log("feed failed %s (%s)" % (url[:60], str(e)[:60]))
            continue
        for it in list(root.iter("item")) + list(root.iter("{http://www.w3.org/2005/Atom}entry")):
            title = it.findtext("title") or it.findtext("{http://www.w3.org/2005/Atom}title") or ""
            link = it.findtext("link") or ""
            if not link:
                el = it.find("{http://www.w3.org/2005/Atom}link")
                link = el.get("href") if el is not None else ""
            desc = re.sub(r"<[^>]+>", " ", it.findtext("description") or it.findtext("{http://www.w3.org/2005/Atom}summary") or "")
            if link and add_page(link, title.strip(), (title + ". " + desc + " " + (it.findtext("pubDate") or ""))):
                total += 1
    return total


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(a) >= 2 and a[0] == "find":
            rows = search(" ".join(a[1:]))
            for i, (u, t, s, f) in enumerate(rows, 1):
                print("%d. %s\n   %s\n   %s" % (i, t, u, s))
            print("(no results)" if not rows else "")
        elif len(a) >= 2 and a[0] == "crawl":
            print("indexed %d pages" % crawl(a[1], int(a[2]) if len(a) > 2 else 20))
        elif len(a) == 2 and a[0] == "add":
            print("indexed:", index_url(a[1]))
        elif a[:2] == ["feed", "update"]:
            print("indexed %d feed items" % feed_update())
        elif len(a) == 3 and a[:2] == ["feed", "add"]:
            feed_add(a[2])
            print("feed added")
        elif a[:1] == ["stats"]:
            print(stats())
        else:
            print("ava-search find <words> | add <url> | crawl <url> [pages] | feed add <rss url> | feed update | stats")
            return 1
    except (urllib.error.URLError, OSError, ValueError, sqlite3.Error) as e:
        print("Error:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
