import base64
import html
import ipaddress
import json
import re
import socket
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote, urljoin, urlparse

NAME = "web"
DESCRIPTION = (
    'Search the internet and read web pages (no browser needed, text only). '
    'args: {"action": "search"|"open"|"follow", "query": "...", "url": "https://...", "n": 1, "limit": 8}. '
    'search = web search, returns titles, links and snippets; '
    'open = read a page as clean text plus a numbered list of its links; '
    'follow = open link number n from the last opened page. '
    'Pages that need JavaScript or a login cannot be read.'
)
UA = "Mozilla/5.0 (Linux; Android 11) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"
MAX_BYTES = 2000000
_last = {"links": []}


def _s(args, key):
    return str(args.get(key, "")).strip()


def check(args):
    if _s(args, "action") in ("search", "open", "follow"):
        return "safe", "reads public web pages"
    return "deny", "unknown web action"


def summarize(args):
    return "%s %s" % (_s(args, "action"), _s(args, "query") or _s(args, "url") or _s(args, "n"))


def _public(url):
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("only http/https links are allowed")
    for info in socket.getaddrinfo(p.hostname, None):
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValueError("local/private addresses are blocked")


WIKI_UA = "AVA-agent/0.1 (https://github.com/AlaminXLabs/ava; personal assistant)"


def _fetch(url, data=None, ua=UA):
    _public(url)
    req = urllib.request.Request(url, data=data, headers={"User-Agent": ua, "Accept-Language": "en,bn;q=0.8"})
    with urllib.request.urlopen(req, timeout=20) as r:
        _public(r.geturl())
        raw = r.read(MAX_BYTES)
        charset = r.headers.get_content_charset() or "utf-8"
    return raw.decode(charset, errors="replace"), r.geturl()


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head", "template"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section", "article"}

    def __init__(self, base):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.base, self.out, self.links, self.skip, self.href = base, [], [], 0, None
        self.title, self.in_title = "", False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        if tag == "body":
            self.skip = 0
        if tag in self.SKIP:
            self.skip += 1
        if tag in self.BLOCK:
            self.out.append("\n")
        if tag == "a" and not self.skip:
            self.href = dict(attrs).get("href")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == "a":
            self.href = None

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.skip:
            return
        t = " ".join(data.split())
        if not t:
            return
        self.out.append(t + " ")
        if self.href and self.href.startswith(("http", "/")) and len(self.links) < 40:
            url = urljoin(self.base, self.href)
            if url not in [u for _, u in self.links]:
                self.links.append((t[:70], url))


def _page_text(body, base):
    p = _Text(base)
    p.feed(body)
    text = re.sub(r"\n\s*\n+", "\n\n", "".join(p.out)).strip()
    if p.title.strip():
        text = "TITLE: " + " ".join(p.title.split()) + "\n\n" + text
    return text, p.links


def _ddg_results(body):
    rows = []
    for m in re.finditer(r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', body, re.S):
        href, title = html.unescape(m.group(1)), re.sub(r"<[^>]+>", "", m.group(2))
        if "uddg=" in href:
            href = parse_qs(urlparse(href if "//" in href else "//x" + href).query).get("uddg", [href])[0]
        snip = re.search(r'class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>', body[m.end():m.end() + 3000], re.S)
        rows.append((html.unescape(title).strip(), href, html.unescape(re.sub(r"<[^>]+>", "", snip.group(1))).strip() if snip else ""))
    return rows


def _wiki(query, limit):
    body, _ = _fetch("https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=%d&srsearch=%s" % (limit, quote(query)), None, WIKI_UA)
    out = []
    for h in json.loads(body).get("query", {}).get("search", []):
        out.append((h["title"], "https://en.wikipedia.org/wiki/" + quote(h["title"].replace(" ", "_")),
                    html.unescape(re.sub(r"<[^>]+>", "", h.get("snippet", "")))))
    return out


def _tag_attr(tag, name):
    m = re.search(name + r'=["\']([^"\']+)["\']', tag)
    return html.unescape(m.group(1)) if m else ""


def _plain(x):
    return html.unescape(re.sub(r"<[^>]+>", "", x)).strip()


def _ddg_lite(query, limit):
    body, _ = _fetch("https://lite.duckduckgo.com/lite/", ("q=" + quote(query)).encode())
    rows = []
    for m in re.finditer(r"<a ([^>]*result-link[^>]*)>(.*?)</a>", body, re.S):
        href = _tag_attr(m.group(1), "href")
        if "uddg=" in href:
            href = parse_qs(urlparse(href if "//" in href else "//x" + href).query).get("uddg", [href])[0]
        sn = re.search(r"result-snippet[^>]*>(.*?)</td>", body[m.end():m.end() + 2000], re.S)
        rows.append((_plain(m.group(2)), href, _plain(sn.group(1)) if sn else ""))
    if not rows:
        raise ValueError("no results parsed (%s)" % _hint(body))
    return rows


def _mojeek(query, limit):
    body, _ = _fetch("https://www.mojeek.com/search?q=" + quote(query))
    rows = []
    for m in re.finditer(r"<a ([^>]*class=\"[^\"]*\btitle\b[^\"]*\"[^>]*)>(.*?)</a>", body, re.S):
        sn = re.search(r'<p class="s">(.*?)</p>', body[m.end():m.end() + 2000], re.S)
        rows.append((_plain(m.group(2)), _tag_attr(m.group(1), "href"), _plain(sn.group(1)) if sn else ""))
    if not rows:
        raise ValueError("no results parsed (%s)" % _hint(body))
    return rows


def _hint(body):
    low = body.lower()
    marks = [w for w in ("captcha", "unusual traffic", "anomaly", "robot", "consent", "javascript") if w in low]
    return "%d bytes%s" % (len(body), ", mentions: " + "/".join(marks) if marks else "")


def _ddg(query, limit):
    body, _ = _fetch("https://html.duckduckgo.com/html/", ("q=" + quote(query)).encode())
    rows = _ddg_results(body)
    if not rows:
        raise ValueError("no results parsed (%s)" % _hint(body))
    return rows


def _bing_url(href):
    href = html.unescape(href)
    if "bing.com/ck/a" in href:
        u = parse_qs(urlparse(href).query).get("u", [""])[0]
        if u.startswith("a1"):
            try:
                raw = u[2:] + "=" * (-len(u[2:]) % 4)
                return base64.urlsafe_b64decode(raw).decode()
            except (ValueError, UnicodeDecodeError):
                pass
    return href


def _bing(query, limit):
    body, _ = _fetch("https://www.bing.com/search?q=" + quote(query))
    rows = []
    for blk in re.findall(r'<li class="b_algo".*?</li>', body, re.S):
        m = re.search(r'<h2[^>]*><a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', blk, re.S)
        if not m:
            continue
        sn = re.search(r"<p[^>]*>(.*?)</p>", blk, re.S)
        rows.append((html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip(), _bing_url(m.group(1)),
                     html.unescape(re.sub(r"<[^>]+>", "", sn.group(1))).strip() if sn else ""))
    if not rows:
        raise ValueError("no results parsed (%s)" % _hint(body))
    return rows


def _news(query, limit):
    bn = re.search("[\u0980-\u09FF]", query) is not None
    loc = "hl=bn&gl=BD&ceid=BD:bn" if bn else "hl=en&gl=BD&ceid=BD:en"
    body, _ = _fetch("https://news.google.com/rss/search?q=%s&%s" % (quote(query), loc))
    rows = []
    for it in ET.fromstring(body).iter("item"):
        title = (it.findtext("title") or "").strip()
        desc = html.unescape(re.sub(r"<[^>]+>", " ", it.findtext("description") or "")).strip()
        rows.append((title, (it.findtext("link") or "").strip(), ((it.findtext("pubDate") or "") + " " + desc)[:200]))
    return rows


NEWS_WORDS = ("news", "headline", "breaking", "খবর", "সংবাদ", "নিউজ", "আজকের", "সর্বশেষ")
_down = {}


def search(query, limit):
    engines = [("duckduckgo", _ddg), ("ddg-lite", _ddg_lite), ("bing", _bing), ("mojeek", _mojeek), ("wikipedia", _wiki)]
    if any(w in query.lower() for w in NEWS_WORDS):
        engines.insert(0, ("google-news", _news))
    rows, notes = [], []
    for name, fn in engines:
        if _down.get(name, 0) > time.time():
            notes.append("%s: paused" % name)
            continue
        try:
            rows = fn(query, limit)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(min(float(e.headers.get("Retry-After") or 2), 5))
            _down[name] = time.time() + (120 if e.code in (429, 403, 202) else 30)
            notes.append("%s: HTTP %s" % (name, e.code))
            continue
        except (urllib.error.URLError, OSError, ValueError, ET.ParseError) as e:
            _down[name] = time.time() + 30
            notes.append("%s: %s" % (name, str(e)[:130]))
            continue
        if rows:
            notes.append("answered by " + name)
            break
        notes.append("%s: no results" % name)
    if not rows:
        return "ERROR: all search engines failed (%s)" % "; ".join(notes)
    rows = rows[:limit]
    _last["links"] = [(t, u) for t, u, _ in rows]
    return "[%s]\n" % "; ".join(notes) + "\n".join("%d. %s\n   %s\n   %s" % (i, t, u, sn[:200]) for i, (t, u, sn) in enumerate(rows, 1))


def _open(url):
    body, final = _fetch(url)
    text, links = _page_text(body, final)
    _last["links"] = links
    out = text[:6000] + ("\n...(cut)" if len(text) > 6000 else "")
    if links:
        out += "\n\nLINKS:\n" + "\n".join("%d. %s -> %s" % (i, t, u) for i, (t, u) in enumerate(links[:30], 1))
    return "URL: %s\n\n%s" % (final, out)


def run(args, cwd=None):
    action = _s(args, "action")
    try:
        if action == "search":
            if not _s(args, "query"):
                return "ERROR: query required"
            return search(_s(args, "query"), max(1, min(int(_s(args, "limit") or 8), 15)))
        if action == "open":
            return _open(_s(args, "url"))
        if action == "follow":
            n = int(_s(args, "n") or 0)
            if not 1 <= n <= len(_last["links"]):
                return "ERROR: no such link number; open or search first"
            return _open(_last["links"][n - 1][1])
        return "ERROR: unknown action"
    except (urllib.error.URLError, OSError, ValueError) as e:
        return "ERROR: %s" % e


# KEEP_KNOWLEDGE: remember search results
_plain_run = run


def run(args, cwd=None):
    result = _plain_run(args, cwd)
    if str(args.get("action", "")).strip() == "search" and not str(result).startswith(
            ("ERROR", "DENIED")):
        try:
            from .. import knowledge
            knowledge.save(str(args.get("query", "")), str(result))
        except Exception:
            pass
    return result


# ------------------------------------------------ FIX: two more free search sources
def _feed(url, query, limit):
    body, _ = _fetch(url)
    rows = []
    for it in ET.fromstring(body).iter("item"):
        rows.append(((it.findtext("title") or "").strip(), (it.findtext("link") or "").strip(),
                     _plain(it.findtext("description") or "")[:200]))
    return rows[:limit]


def _search_more(query, limit):
    result = _plain_search(query, limit)
    if not result.startswith("ERROR"):
        return result
    bn = re.search("[\u0980-\u09FF]", query) is not None
    loc = "hl=bn&gl=BD&ceid=BD:bn" if bn else "hl=en&gl=BD&ceid=BD:en"
    for name, url in (("bing-rss", "https://www.bing.com/search?format=rss&q=" + quote(query)),
                      ("google-news", "https://news.google.com/rss/search?q=%s&%s" % (quote(query), loc))):
        try:
            rows = _feed(url, query, limit)
        except (urllib.error.URLError, OSError, ValueError, ET.ParseError):
            continue
        if rows:
            _last["links"] = [(t, u) for t, u, _ in rows]
            return "[answered by %s]\n" % name + "\n".join(
                "%d. %s\n   %s\n   %s" % (i, t, u, s) for i, (t, u, s) in enumerate(rows, 1))
    return result


_plain_search, search = search, _search_more
