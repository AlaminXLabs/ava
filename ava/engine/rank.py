"""AVA's own ranking: BM25 plus coverage, phrase, proximity, title, link authority and freshness."""
import difflib
import math
import re
import sqlite3
import time
from urllib.parse import urlparse

from . import text as tx

TRUSTED = ("wikipedia.org", "python.org", "developer.android.com", "developer.mozilla.org", "kotlinlang.org",
           "git-scm.com", "docs.github.com", "termux.dev", "sqlite.org", "gov.bd", ".gov", ".edu")


def host(url):
    name = urlparse(url).netloc.lower()
    return name[4:] if name.startswith("www.") else name


def ensure(c):
    c.execute("create table if not exists links (src_host text, dst text, primary key (src_host, dst))")
    c.execute("create index if not exists links_dst on links(dst)")


def correct(c, words):
    """Fix a misspelt word using the words that really occur in AVA's index."""
    try:
        c.execute("create virtual table if not exists temp.vocab using fts5vocab(main, idx_fts, 'row')")
    except sqlite3.OperationalError:
        return words, []
    fixed, changed = [], []
    for w in words:
        stem = tx.stem(w)
        if len(w) < 4 or c.execute("select 1 from temp.vocab where term >= ? and term < ? limit 1",
                                   (stem, stem + "\U0010ffff")).fetchone():
            fixed.append(w)
            continue
        near = [r[0] for r in c.execute(
            "select term from temp.vocab where term >= ? and term < ? and length(term) between ? and ? "
            "order by cnt desc limit 4000", (w[0], w[0] + "\U0010ffff", len(w) - 2, len(w) + 2))]
        best = difflib.get_close_matches(w, near, 1, 0.75)
        fixed.append(best[0] if best else w)
        if best:
            changed.append((w, best[0]))
    return fixed, changed


def coverage(words, *texts):
    low = tx.normalize(" ".join(texts))
    return sum(1 for w in words if tx.stem(w) in low) / float(len(words) or 1)


def snippet(body, words, size=280):
    low = body.lower()
    spots = [m.start() for w in words for m in list(re.finditer(re.escape(tx.stem(w)), low))[:30]]
    best, score = 0, -1
    for at in sorted(spots):
        start = max(0, at - 60)
        window = low[start:start + size]
        found = sum(3 for w in words if tx.stem(w) in window)
        if found > score:
            best, score = start, found
    cut = body[best:best + size].strip()
    return ("..." if best else "") + cut + ("..." if best + size < len(body) else "")


def _candidates(c, words, limit):
    match = " OR ".join('"%s"*' % tx.stem(w).replace('"', '') for w in words)
    try:
        return c.execute(
            "select p.url,p.title,p.body,p.fetched,p.content_hash,bm25(idx_fts,0.0,8.0,1.0) "
            "from idx_fts join pages p on p.url=idx_fts.url where idx_fts match ? "
            "order by bm25(idx_fts,0.0,8.0,1.0) limit ?", (match, limit)).fetchall()
    except sqlite3.OperationalError:
        where = " or ".join("lower(title||' '||body) like ?" for _ in words)
        return [r + (-1.0,) for r in c.execute(
            "select url,title,body,fetched,content_hash from pages where %s limit ?" % where,
            ["%" + tx.stem(w) + "%" for w in words] + [limit])]


def search(c, query, limit=8):
    """-> (rows of (url, title, snippet, fetched), spelling changes)"""
    words = tx.terms(query)
    if not words:
        return [], []
    ensure(c)
    words, changed = correct(c, words)
    phrase = " ".join(words)
    scored = []
    for url, title, body, fetched, digest, bm in _candidates(c, words, 300):
        low_title, low_body = tx.normalize(title), tx.normalize(body)
        cover = coverage(words, low_title, low_body)
        score = max(0.1, -bm) * (0.2 + cover ** 2)
        score += 6 * coverage(words, low_title) + 2 * coverage(words, url)
        if len(words) > 1 and phrase in low_title:
            score += 6
        if len(words) > 1 and phrase in low_body:
            score += 4
        elif len(words) > 1:
            spots = [low_body.find(tx.stem(w)) for w in words]
            if min(spots) >= 0 and max(spots) - min(spots) < 200:
                score += 2
        links = c.execute("select count(*) from links where dst=?", (url,)).fetchone()[0]
        score += 1.5 * math.log1p(links)
        if any(host(url).endswith(t) for t in TRUSTED):
            score += 2.5
        try:
            age = time.time() - time.mktime(time.strptime(fetched, "%Y-%m-%d %H:%M:%S"))
            score += max(0.0, 1.5 - age / (86400 * 30.0))
        except (ValueError, TypeError):
            pass
        version = re.search(r"/(\d{1,2})\.(\d{1,2})/", url)
        if version:
            score += min(int(version.group(1)) * 10 + int(version.group(2)), 500) / 1000.0
        scored.append((score, fetched or "", url, title, body, digest))
    scored.sort(key=lambda r: (r[0], r[1]), reverse=True)
    first, later, seen, per_host = [], [], set(), {}
    for score, fetched, url, title, body, digest in scored:
        key = (digest, title)
        if key in seen:
            continue
        seen.add(key)
        site = host(url)
        per_host[site] = per_host.get(site, 0) + 1
        (first if per_host[site] <= 2 else later).append((url, title, snippet(body, words), fetched))
    return (first + later)[:limit], changed
