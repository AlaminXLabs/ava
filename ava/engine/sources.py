"""Where AVA starts looking. No search engine: known sites, article addresses, feeds and name guesses.

Add your own sites in ~/.ava/search_sites.txt, one per line:  URL word word word
"""
import re
from urllib.parse import quote

from ..cronlib import HOME
from . import text as tx

SITES = HOME / "search_sites.txt"

TOPICS = (
    ("python পাইথন pip django flask", "https://docs.python.org/3/", "https://docs.python.org/3/library/",
     "https://docs.python.org/3/tutorial/", "https://pypi.org/"),
    ("android অ্যান্ড্রয়েড apk gradle studio", "https://developer.android.com/docs",
     "https://developer.android.com/guide"),
    ("kotlin কটলিন compose", "https://kotlinlang.org/docs/home.html"),
    ("java জাভা jdk", "https://dev.java/learn/", "https://docs.oracle.com/en/java/javase/"),
    ("javascript জাভাস্ক্রিপ্ট js html css web ওয়েব", "https://developer.mozilla.org/en-US/docs/Web"),
    ("node nodejs npm", "https://nodejs.org/docs/latest/api/"),
    ("git গিট github", "https://git-scm.com/docs", "https://docs.github.com/en"),
    ("termux টার্মাক্স terminal", "https://wiki.termux.com/wiki/Main_Page", "https://termux.dev/en/"),
    ("linux লিনাক্স bash shell command", "https://www.gnu.org/software/bash/manual/bash.html",
     "https://wiki.archlinux.org/title/Main_page"),
    ("sqlite sql database ডেটাবেস", "https://www.sqlite.org/docs.html"),
    ("telegram টেলিগ্রাম bot বট", "https://core.telegram.org/bots", "https://core.telegram.org/bots/api"),
    ("ai model llm agent মডেল এজেন্ট openrouter", "https://openrouter.ai/docs", "https://huggingface.co/docs"),
    ("বাংলাদেশ bangladesh সরকার government nid passport পাসপোর্ট", "https://bangladesh.gov.bd/",
     "https://www.banglapedia.org/"),
)
NEWS_WORDS = set("news খবর সংবাদ আজকের আজ today latest সর্বশেষ নতুন headline শিরোনাম".split())
FEEDS_BN = ("https://feeds.bbci.co.uk/bengali/rss.xml", "https://www.prothomalo.com/feed",
            "https://bangla.bdnews24.com/?widgetName=rssfeed&widgetId=1150&getXmlFeed=true")
FEEDS_EN = ("https://feeds.bbci.co.uk/news/world/rss.xml", "https://www.thedailystar.net/frontpage/rss.xml",
            "https://www.aljazeera.com/xml/rss/all.xml")


def is_news(query):
    return bool(NEWS_WORDS & set(tx.tokens(query)))


def mine():
    try:
        rows = [line.split() for line in SITES.read_text().splitlines()]
    except OSError:
        return []
    return [(r[0], [tx.normalize(w) for w in r[1:]]) for r in rows if r and r[0].startswith("http")]


def wiki(lang, words):
    return "https://%s.wikipedia.org/wiki/%s" % (lang, quote("_".join(words)))


def starts(query):
    """-> [(priority, url)] ; lower priority is visited first."""
    words = tx.terms(query)
    raw = [w for w in re.findall(r"[^\s?!,।]+", query) if tx.normalize(w) in words]
    found = []
    for url, keys in mine():
        if not keys or set(keys) & set(words):
            found.append((0, url))
    for keys, *urls in TOPICS:
        keyset = set(tx.tokens(keys))
        if any(w in keyset or tx.stem(w) in keyset for w in words):
            found += [(2, u) for u in urls]
    lang = "bn" if tx.is_bangla(query) else "en"
    plain = [tx.stem(w) if tx.is_bangla(w) else w for w in raw]
    if plain:
        found.append((0, wiki(lang, plain)))
        if raw != plain:
            found.append((1, wiki(lang, raw)))
        found += [(1, wiki("bn" if tx.is_bangla(w) else "en", [w]))
                  for w in sorted(plain, key=len, reverse=True)[:3]]
    for w in [w for w in words if re.fullmatch(r"[a-z][a-z0-9-]{3,20}", w)][:2]:
        found += [(3, "https://%s.%s/" % (w, end)) for end in ("org", "com", "dev", "io")]
    if is_news(query):
        found += [(0, u) for u in (FEEDS_BN + FEEDS_EN if lang == "bn" else FEEDS_EN)]
    out, seen = [], set()
    for priority, url in sorted(found):
        if url not in seen:
            seen.add(url)
            out.append((priority, url))
    return out
