"""AVA Independent Search: own crawler, own index, own ranking, own web reader.

No Google, Bing, DuckDuckGo or any search API is used.
"""
import os
import threading
import time

from .. import localsearch
from . import answer, crawl, rank, sources, sync

_lock = threading.Lock()
_asked = {}


def live_on():
    return os.environ.get("AVA_SEARCH_LIVE", "1") != "0"


def _enough(query, rows):
    words = localsearch._terms(query)
    if not rows or not any(rank.coverage(words, r[0], r[1], r[2]) >= 0.99 for r in rows[:3]):
        return False
    if sources.is_news(query):
        newest = max(str(r[3]) for r in rows[:3])
        return newest >= time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 3 * 3600))
    return True


def search(query, limit=8, live=None, seconds=25):
    """Own index first; when it cannot answer, visit the web now. -> (rows, note)"""
    rows = localsearch.search(query, limit)
    live = live_on() if live is None else live and live_on()
    if not live or (_enough(query, rows) or time.time() - _asked.get(query, 0) < 600):
        return rows, ""
    with _lock:
        _asked[query] = time.time()
        sync.auto()
        added = crawl.discover(query, seconds)
    if added:
        sync.auto()
    return localsearch.search(query, limit), "%d new pages read just now" % added


def reply(query, limit=8):
    """A finished, quoted answer for use when no AI model is available."""
    rows, _ = search(query, limit)
    return answer.write(query, [r[0] for r in rows])
