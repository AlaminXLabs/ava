"""Deterministic, offline extraction and relevance-ranked knowledge retrieval.

This is a rule-based sentence extractor, not an LLM or a semantic embedding
engine. Every returned item keeps its source URL for verification.
"""
import re
import sqlite3
from . import localsearch


def _sentences(text):
    text = re.sub(r"(?m)^TITLE:.*$", "", str(text or ""))
    text = re.sub(r"https?://\S+", " ", text)
    parts = re.split(r"(?<=[.!?।])\s+|\n+", text)
    out, seen = [], set()
    for part in parts:
        s = re.sub(r"\s+", " ", part).strip(" \t-•|")
        if len(s) < 35 or len(s) > 500:
            continue
        key = s.casefold()
        if key not in seen and not re.fullmatch(r"[\W\d_]+", s):
            seen.add(key)
            out.append(s)
    return out


def extract(url=None, query=None, limit=100):
    """Extract candidate sentences from indexed pages; optionally filter by query."""
    c = localsearch._db()
    if url:
        rows = c.execute("select url,title,body from pages where url=?", (url,)).fetchall()
    elif query:
        rows = [(u, t, s) for u, t, s, _ in localsearch.search(query, min(50, max(1, int(limit))))]
        ids = [r[0] for r in rows]
        rows = []
        for item in ids:
            found = c.execute("select url,title,body from pages where url=?", (item,)).fetchone()
            if found:
                rows.append(found)
    else:
        rows = c.execute("select url,title,body from pages order by fetched desc limit ?",
                         (min(500, max(1, int(limit))),)).fetchall()
    c.execute("create table if not exists knowledge_items (id integer primary key, source_url text not null, sentence text not null, sentence_hash text not null unique, extracted_at text not null default current_timestamp)")
    added = 0
    import hashlib
    for source, title, body in rows:
        for sentence in _sentences((title or "") + ". " + (body or "")):
            digest = hashlib.sha256((source + "\n" + sentence.casefold()).encode("utf-8", "replace")).hexdigest()
            cur = c.execute("insert or ignore into knowledge_items(source_url,sentence,sentence_hash) values(?,?,?)",
                            (source, sentence, digest))
            added += cur.rowcount
    c.commit()
    total = c.execute("select count(*) from knowledge_items").fetchone()[0]
    c.close()
    return {"added": added, "total": total, "sources": len(rows)}


def _terms(query):
    from .engine import text
    return [x for x in text.terms(query) if len(x) > 1]


def _version_score(url, title):
    """Small tie-breaker for versioned documentation URLs (e.g. /3.15/ vs /2.7/)."""
    match = re.search(r"(?:^|[/_-])(\d{1,2})\.(\d{1,2})(?:\.\d+)?(?:[/_-]|$)",
                      (str(url) + " " + str(title)).casefold())
    if not match:
        return 0
    try:
        return min(int(match.group(1)) * 10 + int(match.group(2)), 500)
    except ValueError:
        return 0


def search(query, limit=10):
    """Return deduplicated, query-ranked facts with source and extraction date.

    Ranking is transparent lexical relevance + source title + documentation
    version + recency. It is not semantic/vector search.
    """
    terms = _terms(query)
    if not terms:
        return []
    limit = max(1, min(int(limit), 50))
    c = localsearch._db()
    try:
        rows = c.execute(
            "select k.sentence,k.source_url,k.extracted_at,coalesce(p.title,''),coalesce(p.fetched,'') "
            "from knowledge_items k left join pages p on p.url=k.source_url"
        ).fetchall()
    except sqlite3.OperationalError:
        c.close()
        return []
    c.close()

    phrase = " ".join(terms)
    best = {}
    for sentence, source, extracted, title, fetched in rows:
        sent = str(sentence or "")
        low, title_low = sent.casefold(), str(title or "").casefold()
        hits = sum(1 for term in terms if term in low)
        title_hits = sum(1 for term in terms if term in title_low)
        if not hits and not title_hits:
            continue
        score = hits * 4 + title_hits * 7
        if phrase and phrase in low:
            score += 8
        score += _version_score(source, title)
        # ISO date/time strings sort chronologically; use only as a tie-breaker.
        item = (score, str(fetched or extracted or ""), sent, source, extracted)
        key = re.sub(r"\W+", " ", low, flags=re.UNICODE).strip()
        if key not in best or item[:2] > best[key][:2]:
            best[key] = item
    ranked = sorted(best.values(), key=lambda x: (x[0], x[1]), reverse=True)
    return [(sentence, source, extracted) for _, _, sentence, source, extracted in ranked[:limit]]
