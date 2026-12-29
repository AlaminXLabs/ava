"""AVA's independent web search engine.

Search is performed against AVA's own SQLite index (ranking: engine/rank.py). The
crawlers discover pages from known sites, links, feeds and sitemaps; they do not
query Google, Bing, DuckDuckGo, Mojeek, Wikipedia search, or any other search API.
"""
import json
import re
import sqlite3
import time
import urllib.error
import urllib.robotparser
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse, urldefrag

from .cronlib import HOME

DB = HOME / "search.db"
FEEDS = HOME / "feeds.json"
MAX_PAGES_PER_CRAWL = 100
CRAWL_DELAY = 1.0


def _db():
    """Open the DB and migrate the legacy FTS5 `idx` table safely."""
    HOME.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB))
    c.execute("create table if not exists pages (url text primary key, title text, body text, fetched text, content_hash text)")
    c.execute("create index if not exists pages_fetched on pages(fetched)")

    # Previous AVA versions used `idx` as an FTS5 virtual table. Never ALTER,
    # DROP, or rename it: copy its readable rows into the new `pages` table.
    legacy = c.execute("select type from sqlite_master where name='idx'").fetchone()
    if legacy:
        try:
            cols = {row[1] for row in c.execute("pragma table_info(idx)").fetchall()}
            if {"url", "title", "body"}.issubset(cols):
                fetched_expr = "fetched" if "fetched" in cols else "''"
                legacy_rows = c.execute("select url,title,body,%s from idx" % fetched_expr).fetchall()
                import hashlib
                for url, title, body, fetched in legacy_rows:
                    title = _clean(title or url)[:300]
                    body = _clean(body)[:60000]
                    digest = hashlib.sha256((title + "\n" + body).encode("utf-8", "replace")).hexdigest()
                    c.execute("insert or ignore into pages(url,title,body,fetched,content_hash) values(?,?,?,?,?)",
                              (url, title, body, fetched or "", digest))
        except sqlite3.Error:
            # Preserve legacy data and let the new index continue independently.
            pass

    fts_available = True
    try:
        c.execute("create table if not exists ava_search_meta (key text primary key, value text)")
        row = c.execute("select value from ava_search_meta where key='schema_version'").fetchone()
        if row and row[0] != "3":
            c.execute("drop table if exists idx_fts")  # old tokenizer split Bangla words
        # M* keeps Bangla vowel signs inside their words
        c.execute("create virtual table if not exists idx_fts using fts5(url unindexed, title, body, "
                  "tokenize=\"unicode61 categories 'L* M* N* Co'\")")
    except sqlite3.OperationalError:
        fts_available = False
    c.execute("create table if not exists ava_search_meta (key text primary key, value text)")
    version = c.execute("select value from ava_search_meta where key='schema_version'").fetchone()
    if fts_available and (not version or version[0] != "3"):
        c.execute("delete from idx_fts")
        c.execute("insert into idx_fts(url,title,body) select url,title,body from pages")
    c.execute("insert or replace into ava_search_meta(key,value) values('schema_version','3')")
    c.commit()
    return c


def _clean(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def add_page(url, title, body):
    """Store extracted text, not the raw downloaded HTML."""
    import hashlib
    body = _clean(body)[:60000]
    title = _clean(title or url)[:300]
    if not body and not title:
        return False
    digest = hashlib.sha256((title + "\n" + body).encode("utf-8", "replace")).hexdigest()
    c = _db()
    old = c.execute("select content_hash from pages where url=?", (url,)).fetchone()
    if old and old[0] == digest:
        c.close()
        return False
    fetched = time.strftime("%Y-%m-%d %H:%M:%S")
    c.execute("insert or replace into pages(url,title,body,fetched,content_hash) values(?,?,?,?,?)",
              (url, title, body, fetched, digest))
    try:
        c.execute("delete from idx_fts where url=?", (url,))
        c.execute("insert into idx_fts(url,title,body) values(?,?,?)", (url, title, body))
    except sqlite3.OperationalError:
        pass
    c.commit()
    c.close()
    return True


def _terms(query):
    from .engine import text
    return text.terms(query)


def search(query, limit=8):
    """Ranked results from AVA's own index: [(url, title, snippet, fetched)]."""
    from .engine import rank
    limit = max(1, min(int(limit), 50))
    c = _db()
    try:
        return rank.search(c, query, limit)[0]
    finally:
        c.close()


def duplicates(limit=30):
    """Return URLs that share identical extracted content hashes."""
    c = _db()
    rows = c.execute("select content_hash, count(*), group_concat(url, char(10)) from pages where content_hash is not null and content_hash != '' group by content_hash having count(*) > 1 order by count(*) desc limit ?", (max(1, min(int(limit), 100)),)).fetchall()
    c.close()
    return rows


def stats():
    c = _db()
    n = c.execute("select count(*) from pages").fetchone()[0]
    last = c.execute("select max(fetched) from pages").fetchone()[0]
    try:
        mode = "FTS5 + relevance ranking"
        c.execute("select count(*) from idx_fts").fetchone()
    except sqlite3.OperationalError:
        mode = "SQLite text matching + relevance ranking"
    c.close()
    return "%d pages indexed; last added %s; mode: %s" % (n, last or "never", mode)


def _web():
    from .tools import web
    return web


def index_url(url, store=True):
    """Fetch one page on demand. Store only extracted text when store=True."""
    web = _web()
    body, final = web._fetch(url)
    text, _ = web._page_text(body, final)
    m = re.match(r"TITLE: (.*)\n", text)
    title = m.group(1) if m else final
    ok = add_page(final, title, text) if store else bool(text)
    return final, ok, title, text


def _robots(start):
    web = _web()
    p = urlparse(start)
    robots_url = "%s://%s/robots.txt" % (p.scheme, p.netloc)
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)
    try:
        body, _ = web._fetch(robots_url)
        rp.parse(body.splitlines())
        return rp
    except Exception:
        # If robots.txt cannot be read, do not assume permission to crawl.
        return None


def _sitemap_urls(start, rp):
    web = _web()
    p = urlparse(start)
    candidates = []
    if rp:
        candidates.extend(rp.site_maps() or [])
    candidates.append("%s://%s/sitemap.xml" % (p.scheme, p.netloc))
    found = []
    for sm in candidates[:3]:
        try:
            raw, final = web._fetch(sm)
            root = ET.fromstring(raw)
            for node in root.iter():
                if node.tag.endswith("loc") and node.text:
                    u = node.text.strip()
                    if urlparse(u).netloc == p.netloc:
                        found.append(u)
                        if len(found) >= MAX_PAGES_PER_CRAWL:
                            return found
        except Exception:
            continue
    return found


def crawl(start, max_pages=20, log=print):
    """Polite same-host crawl from a user-supplied URL, links and sitemap."""
    start = urldefrag(start)[0]
    p = urlparse(start)
    if p.scheme not in ("http", "https") or not p.netloc:
        raise ValueError("crawl needs a full http(s) URL")
    max_pages = max(1, min(int(max_pages), MAX_PAGES_PER_CRAWL))
    rp = _robots(start)
    if rp is None:
        raise ValueError("could not verify robots.txt; crawl stopped safely. You can still use one-page add if permitted.")
    web = _web()
    host = p.netloc.lower()
    queue = [start] + _sitemap_urls(start, rp)
    seen, done, visited = set(), 0, 0
    max_visits = min(MAX_PAGES_PER_CRAWL * 3, max_pages * 4)
    while queue and done < max_pages and visited < max_visits:
        url = urldefrag(queue.pop(0))[0]
        if url in seen:
            continue
        seen.add(url)
        visited += 1
        if urlparse(url).netloc.lower() != host or not rp.can_fetch("AVA-agent", url):
            continue
        try:
            body, final = web._fetch(url)
            text, links = web._page_text(body, final)
        except (urllib.error.URLError, OSError, ValueError) as e:
            log("skip %s (%s)" % (url, str(e)[:80]))
            continue
        m = re.match(r"TITLE: (.*)\n", text)
        if add_page(final, m.group(1) if m else final, text):
            done += 1
            log("[%d/%d] %s" % (done, max_pages, final))
        for _, link in links:
            link = urldefrag(link)[0]
            if urlparse(link).netloc.lower() == host and link not in seen and link not in queue:
                queue.append(link)
        if queue and done < max_pages:
            time.sleep(CRAWL_DELAY)
    return done


def feeds():
    try:
        return json.loads(FEEDS.read_text())
    except (OSError, ValueError):
        return []


def feed_add(url):
    rows = feeds()
    if url not in rows:
        rows.append(url)
    HOME.mkdir(parents=True, exist_ok=True)
    FEEDS.write_text(json.dumps(rows, indent=1))


def feed_update(log=print):
    """Index user-added RSS/Atom feeds; no default third-party search feeds."""
    web = _web()
    total = 0
    for url in feeds():
        try:
            body, _ = web._fetch(url)
            root = ET.fromstring(body)
        except Exception as e:
            log("feed failed %s (%s)" % (url[:60], str(e)[:60]))
            continue
        for it in list(root.iter("item")) + list(root.iter("{http://www.w3.org/2005/Atom}entry")):
            title = it.findtext("title") or it.findtext("{http://www.w3.org/2005/Atom}title") or ""
            link = it.findtext("link") or ""
            if not link:
                el = it.find("{http://www.w3.org/2005/Atom}link")
                link = el.get("href") if el is not None else ""
            desc = re.sub(r"<[^>]+>", " ", it.findtext("description") or it.findtext("{http://www.w3.org/2005/Atom}summary") or "")
            if link and add_page(link, title.strip(), title + ". " + desc):
                total += 1
    return total


def github_push(repo):
    """Back up the local index in bounded JSONL chunks to GitHub."""
    from . import config
    from .providers import github as gh
    cfg = config.load()
    token = (cfg.get("github") or {}).get("token")
    if not token:
        raise ValueError("GitHub token is not configured; configure it with ava github first")
    if not re.match(r"^[\w.-]+/[\w.-]+$", repo):
        raise ValueError("repository must be owner/name")
    c = _db()
    rows = c.execute("select url,title,body,fetched from pages order by url").fetchall()
    c.close()
    chunks, current, size = [], [], 0
    for u, t, b, f in rows:
        line = json.dumps({"url": u, "title": t, "text": b, "fetched": f}, ensure_ascii=False) + "\n"
        if current and size + len(line.encode("utf-8")) > 250000:
            chunks.append("".join(current)); current, size = [], 0
        current.append(line); size += len(line.encode("utf-8"))
    if current:
        chunks.append("".join(current))
    files = []
    for i, content in enumerate(chunks, 1):
        path = "ava-search/pages/%04d.jsonl" % i
        gh.put_file(token, repo, path, content, "Back up AVA search knowledge chunk %04d" % i)
        files.append(path)
    manifest = json.dumps({"format": 1, "pages": len(rows), "files": files,
                           "updated": time.strftime("%Y-%m-%d %H:%M:%S")}, ensure_ascii=False, indent=2)
    gh.put_file(token, repo, "ava-search/manifest.json", manifest, "Update AVA search knowledge manifest")
    return "backed up %d indexed pages in %d files to %s" % (len(rows), len(chunks), repo)


def github_pull(repo):
    """Restore indexed text from a user-selected GitHub repository."""
    from . import config
    from .providers import github as gh
    cfg = config.load()
    token = (cfg.get("github") or {}).get("token")
    if not token:
        raise ValueError("GitHub token is not configured; configure it with ava github first")
    if not re.match(r"^[\w.-]+/[\w.-]+$", repo):
        raise ValueError("repository must be owner/name")
    manifest = json.loads(gh.get_text(token, repo, "ava-search/manifest.json"))
    count = 0
    for path in manifest.get("files", []):
        if not isinstance(path, str) or not path.startswith("ava-search/pages/") or ".." in path.split("/"):
            continue
        raw = gh.get_text(token, repo, path)
        for line in raw.splitlines():
            try:
                item = json.loads(line)
                if item.get("url") and add_page(item["url"], item.get("title", ""), item.get("text", "")):
                    count += 1
            except (ValueError, TypeError, KeyError):
                continue
    return "restored/updated %d pages from %s; %s" % (count, repo, stats())



def export_jsonl(path):
    """Export indexed page text to a portable UTF-8 JSONL backup."""
    from pathlib import Path
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    c = _db()
    rows = c.execute("select url,title,body,fetched from pages order by url").fetchall()
    c.close()
    # Write to a sibling temporary file and replace only after a complete export.
    temp = target.with_name(target.name + ".tmp")
    try:
        with temp.open("w", encoding="utf-8") as out:
            for url, title, body, fetched in rows:
                out.write(json.dumps({"url": url, "title": title, "text": body,
                                      "fetched": fetched}, ensure_ascii=False) + "\n")
        temp.replace(target)
    except Exception:
        try: temp.unlink()
        except OSError: pass
        raise
    return len(rows)


def import_jsonl(path, max_bytes=50_000_000, max_rows=100_000):
    """Import a local JSONL backup with strict URL and field bounds."""
    from pathlib import Path
    target = Path(path).expanduser()
    if not target.is_file():
        raise ValueError("backup file does not exist")
    if target.stat().st_size > max_bytes:
        raise ValueError("backup file exceeds 50 MB safety limit")
    added = skipped = 0
    with target.open("r", encoding="utf-8") as source:
        for number, line in enumerate(source, 1):
            if number > max_rows:
                raise ValueError("backup exceeds 100000 rows safety limit")
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                url = str(item.get("url", "")).strip()
                title = str(item.get("title", ""))[:300]
                body = str(item.get("text", item.get("body", "")))[:60000]
                parsed = urlparse(url)
                if parsed.scheme not in ("http", "https") or not parsed.netloc or not body.strip():
                    skipped += 1
                    continue
                if add_page(url, title, body):
                    added += 1
                else:
                    skipped += 1
            except (ValueError, TypeError, AttributeError):
                skipped += 1
    return {"added": added, "skipped": skipped}


def remove_page(url):
    """Remove one exact URL from the local page and extracted-knowledge tables."""
    c = _db()
    cur = c.execute("delete from pages where url=?", (url,))
    removed = cur.rowcount
    try:
        c.execute("delete from idx_fts where url=?", (url,))
    except sqlite3.OperationalError:
        pass
    try:
        c.execute("delete from knowledge_items where source_url=?", (url,))
    except sqlite3.OperationalError:
        pass
    c.commit()
    c.close()
    return removed > 0


def rebuild_fts():
    """Rebuild the FTS5 mirror from the authoritative pages table."""
    c = _db()
    try:
        c.execute("delete from idx_fts")
        c.execute("insert into idx_fts(url,title,body) select url,title,body from pages")
        count = c.execute("select count(*) from pages").fetchone()[0]
        c.commit()
        return count
    except sqlite3.OperationalError as exc:
        raise RuntimeError("FTS5 is unavailable in this Python SQLite build: %s" % exc)
    finally:
        c.close()


def refresh_url(url):
    """Fetch and update one already indexed or new public page."""
    final, changed, title, text = index_url(url, store=True)
    return {"url": final, "changed": changed, "title": title}


def main(argv=None):
    import sys
    a = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(a) >= 2 and a[0] == "find":
            from . import engine
            rows, note = engine.search(" ".join(a[1:]))
            if note:
                print(note)
            for i, (u, t, s, f) in enumerate(rows, 1):
                print("%d. %s\n   %s\n   %s" % (i, t, u, s))
            if not rows:
                print("(nothing found)")
        elif len(a) >= 2 and a[0] == "ask":
            from . import engine
            print(engine.reply(" ".join(a[1:])) or "(nothing found)")
        elif a == ["ui"]:
            from . import search_api
            search_api.serve()
        elif len(a) == 2 and a[0] == "spider":
            from .engine import spider
            spider.switch(a[1] == "on")
        elif a == ["sync"]:
            from .engine import sync
            print(sync.push())
        elif a == ["restore"]:
            from .engine import sync
            print(sync.pull())
        elif len(a) >= 2 and a[0] == "crawl":
            print("indexed %d pages" % crawl(a[1], int(a[2]) if len(a) > 2 else 20))
        elif len(a) == 2 and a[0] == "add":
            print("indexed:", index_url(a[1])[0])
        elif len(a) == 2 and a[0] == "fetch":
            from . import smartfetch
            result = smartfetch.fetch(a[1], save=False)
            print("URL:", result["url"])
            print("TITLE:", result["title"])
            print(result["text"])
        elif a[:2] == ["feed", "update"]:
            print("indexed %d feed items" % feed_update())
        elif len(a) == 3 and a[:2] == ["feed", "add"]:
            feed_add(a[2]); print("feed added")
        elif a[:1] == ["stats"]:
            print(stats())
        elif a[:1] == ["duplicates"]:
            rows = duplicates()
            print("\n\n".join("%d copies:\n%s" % (n, urls) for _, n, urls in rows) or "no identical-content duplicates found")
        elif a[:1] == ["extract"]:
            from . import knowledge_extractor
            result = knowledge_extractor.extract(query=" ".join(a[1:]) or None)
            print("extracted %d new items from %d pages; %d total" % (result["added"], result["sources"], result["total"]))
        elif a[:1] == ["knowledge"]:
            from . import knowledge_extractor
            rows = knowledge_extractor.search(" ".join(a[1:]))
            print("\n".join("- %s\n  Source: %s" % (sentence, url) for sentence,url,_ in rows) or "no extracted knowledge; run ava-search extract first")
        elif len(a) == 2 and a[0] == "export":
            print("exported %d pages to %s" % (export_jsonl(a[1]), a[1]))
        elif len(a) == 2 and a[0] == "import":
            result = import_jsonl(a[1])
            print("imported %d pages; skipped %d" % (result["added"], result["skipped"]))
        elif len(a) == 2 and a[0] == "remove":
            print("removed" if remove_page(a[1]) else "URL not found")
        elif len(a) == 2 and a[0] == "refresh":
            result = refresh_url(a[1])
            print(("updated " if result["changed"] else "unchanged ") + result["url"])
        elif a[:1] == ["rebuild"]:
            print("rebuilt FTS index from %d pages" % rebuild_fts())
        else:
            print("ava-search find <words> | ask <question> | ui | spider on/off | sync | restore | fetch <url> | add <url> | refresh <url> | remove <url> | crawl <url> [pages] | extract [query] | knowledge <query> | duplicates | export <file.jsonl> | import <file.jsonl> | rebuild | feed add <rss-url> | feed update | stats")
            return 1
    except Exception as e:
        print("Error:", e); return 1
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
