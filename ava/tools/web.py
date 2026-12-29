"""AVA web access backed by AVA's own index and direct page reader.

The search action never queries an external search engine or search API. It
searches AVA's local SQLite index. The open/follow actions fetch a requested
public URL directly and do not persist the page unless explicitly requested.
"""
import ipaddress
import re
import socket
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

NAME = "web"
DESCRIPTION = (
    "AVA's own search engine and web reader (no Google, Bing, DuckDuckGo or search API). "
    'args: {"action":"search|open|follow", "query":"...", "url":"https://...", "n":1, "limit":8, "save":false}. '
    "search looks in AVA's own index and, when that is not enough, AVA's crawler reads the web right then "
    "(Bangla or English). open reads a URL live; follow opens a numbered link from the last page or search. "
    "Use open on the best results before stating important facts."
)
UA = "AVA-agent/0.2 (+https://github.com/AlaminXLabs/ava; independent crawler)"
MAX_BYTES = 2_000_000
_last = {"links": []}


def _s(args, key):
    return str(args.get(key, "")).strip()


def check(args):
    if _s(args, "action") in ("search", "open", "follow"):
        return "safe", "searches AVA's local index or reads a public web page"
    return "deny", "unknown web action"


def summarize(args):
    return "%s %s" % (_s(args, "action"), _s(args, "query") or _s(args, "url") or _s(args, "n"))


def _public(url):
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("only http/https links are allowed")
    # Resolve all addresses to reduce SSRF/rebinding exposure.
    for info in socket.getaddrinfo(p.hostname, None):
        ip = ipaddress.ip_address(info[4][0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            raise ValueError("local/private addresses are blocked")


def _fetch(url, data=None, ua=UA):
    _public(url)
    req = urllib.request.Request(url, data=data, headers={"User-Agent": ua, "Accept-Language": "en,bn;q=0.8"})
    with urllib.request.urlopen(req, timeout=20) as r:
        _public(r.geturl())
        raw = r.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("page exceeds the 2 MB fetch limit")
        charset = r.headers.get_content_charset() or "utf-8"
        final = r.geturl()
    return raw.decode(charset, errors="replace"), final


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head", "template"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section", "article"}

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.out, self.links = base, [], []
        self.skip, self.href, self.title, self.in_title = 0, None, "", False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title": self.in_title = True
        if tag in self.SKIP: self.skip += 1
        if tag in self.BLOCK: self.out.append("\n")
        if tag == "a" and not self.skip: self.href = attrs.get("href")

    def handle_endtag(self, tag):
        if tag == "title": self.in_title = False
        if tag in self.SKIP and self.skip: self.skip -= 1
        if tag == "a": self.href = None

    def handle_data(self, data):
        if self.in_title: self.title += data
        if self.skip: return
        value = " ".join(data.split())
        if not value: return
        self.out.append(value + " ")
        if self.href and len(self.links) < 60:
            target = urljoin(self.base, self.href)
            if urlparse(target).scheme in ("http", "https") and not any(u == target for _, u in self.links):
                self.links.append((value[:90], target))


def _page_text(body, base):
    parser = _Text(base)
    parser.feed(body)
    text = re.sub(r"\n\s*\n+", "\n\n", "".join(parser.out)).strip()
    title = " ".join(parser.title.split())
    if title: text = "TITLE: " + title + "\n\n" + text
    return text, parser.links


def _open(url, save=False):
    body, final = _fetch(url)
    from ..engine import parser
    title, content, found = parser.read(body, final)
    if len(content) < 200 and "<script" in body:
        from ..engine import browser
        shown = browser.render(final) if browser.binary() else ""
        if shown:
            body = shown
            title, content, found = parser.read(body, final)
    if len(content) >= 200:
        text = ("TITLE: %s\n\n" % title if title else "") + content
        links = [(t, u) for t, u in found if t][:60]
    else:
        text, links = _page_text(body, final)
    _last["links"] = links
    stored = ""
    if save:
        from .. import localsearch
        m = re.match(r"TITLE: (.*)\n", text)
        if localsearch.add_page(final, m.group(1) if m else final, text):
            stored = "\n[extracted text saved to AVA's local index]"
        else:
            stored = "\n[page already indexed or empty]"
    out = text[:6000] + ("\n...(cut; use a browser reader for more)" if len(text) > 6000 else "")
    if links:
        out += "\n\nLINKS:\n" + "\n".join("%d. %s -> %s" % (i, t, u) for i, (t, u) in enumerate(links[:30], 1))
    return "URL: %s\n\n%s%s" % (final, out, stored)


def search(query, limit=8):
    """Search with AVA's own engine; the result links can be followed."""
    from .. import engine
    rows, note = engine.search(query, limit)
    if not rows:
        return ("AVA SEARCH: nothing found, neither in AVA's own index nor on the sites AVA could reach now. "
                "Try other words, an English term, or open a known website with action=open.")
    _last["links"] = [(t, u) for u, t, _, _ in rows]
    out = "[AVA SEARCH • own engine%s]\n" % (", " + note if note else "")
    out += "\n".join("%d. %s\n   %s\n   %s" % (i, t, u, " ".join(sn.split())[:250])
                     for i, (u, t, sn, _) in enumerate(rows, 1))
    checked = engine.answer.write(query, [r[0] for r in rows])
    return out + ("\n\n" + checked if checked else "")


def run(args, cwd=None):
    action = _s(args, "action")
    try:
        if action == "search":
            query = _s(args, "query")
            if not query: return "ERROR: query required"
            return search(query, max(1, min(int(_s(args, "limit") or 8), 15)))
        if action == "open":
            if not _s(args, "url"): return "ERROR: url required"
            return _open(_s(args, "url"), str(args.get("save", "false")).lower() in ("1", "true", "yes"))
        if action == "follow":
            n = int(_s(args, "n") or 0)
            if not 1 <= n <= len(_last["links"]): return "ERROR: no such link number; open or search first"
            return _open(_last["links"][n - 1][1], str(args.get("save", "false")).lower() in ("1", "true", "yes"))
        return "ERROR: unknown action"
    except Exception as e:
        return "ERROR: %s: %s" % (type(e).__name__, e)
