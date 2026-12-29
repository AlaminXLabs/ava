"""On-demand fetch policy for AVA. No background crawling or raw HTML storage."""
from urllib.parse import urlparse
from . import localsearch


def fetch(url, save=False, max_chars=12000):
    """Fetch a public page once; persist extracted text only when save=True."""
    parsed = urlparse(str(url))
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("a full public http(s) URL is required")
    cap = max(500, min(int(max_chars), 50000))
    final, stored, title, text = localsearch.index_url(url, store=bool(save))
    text = str(text or "")
    return {"url": final, "title": title, "text": text[:cap],
            "truncated": len(text) > cap, "saved": bool(stored) if save else False}
