"""AVA Web Reader: main text, title and links of a page, without menus, scripts or ads."""
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin

from . import text as tx

SKIP = {"script", "style", "noscript", "svg", "template", "nav", "footer", "aside", "form", "button",
        "select", "iframe"}
BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "tr", "section", "article", "pre", "table",
         "ul", "ol", "dd", "dt", "blockquote"}
JUNK = re.compile(r"(?i)^(accept( all)? cookies|sign in|log in|subscribe|share|advertisement|বিজ্ঞাপন|"
                  r"skip to (main )?content|read more|আরও পড়ুন)\W*$")


class _Reader(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.title, self.desc = base, "", ""
        self.parts, self.links, self.skip, self.in_title, self.anchor = [], [], [], False, None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "meta" and (attrs.get("name") or attrs.get("property")) in ("description", "og:description"):
            self.desc = self.desc or (attrs.get("content") or "")
        if tag in SKIP:
            self.skip.append(tag)
        if tag in BLOCK:
            self.parts.append("\n")
        if tag == "a" and attrs.get("href"):
            self.anchor = [attrs["href"], ""]

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag in self.skip:
            del self.skip[len(self.skip) - 1 - self.skip[::-1].index(tag):]
        if tag in BLOCK:
            self.parts.append("\n")
        if tag == "a" and self.anchor:
            url = urldefrag(urljoin(self.base, self.anchor[0]))[0]
            if url.startswith(("http://", "https://")) and len(self.links) < 600:
                self.links.append((" ".join(self.anchor[1].split())[:120], url))
            self.anchor = None

    def handle_data(self, data):
        if self.in_title:
            self.title += data
            return
        if self.anchor is not None:
            self.anchor[1] += data
        if not self.skip:
            self.parts.append(data)


def read(body, base):
    """-> (title, clean text, [(anchor, url)])"""
    if body[:5] == "%PDF-" or body[:2000].count("\x00") > 3:
        return "", "", []
    page = _Reader(base)
    try:
        page.feed(body)
    except (ValueError, AssertionError):
        pass
    lines, seen = [], set()
    for line in tx.tidy("".join(page.parts)).split("\n"):
        line = line.strip()
        if len(line) < 3 or JUNK.match(line) or (line in seen and len(line) < 80):
            continue
        seen.add(line)
        lines.append(line)
    content = "\n".join(lines)
    if page.desc and page.desc[:60] not in content:
        content = tx.tidy(page.desc) + "\n" + content
    return tx.tidy(" ".join(page.title.split()))[:300], content, page.links


def feed_items(body):
    """RSS / Atom -> [(title, url, summary)]"""
    try:
        root = ET.fromstring(body.strip())
    except ET.ParseError:
        return []
    atom = "{http://www.w3.org/2005/Atom}"
    out = []
    for item in list(root.iter("item")) + list(root.iter(atom + "entry")):
        title = item.findtext("title") or item.findtext(atom + "title") or ""
        link = (item.findtext("link") or "").strip()
        if not link:
            node = item.find(atom + "link")
            link = node.get("href", "") if node is not None else ""
        summary = item.findtext("description") or item.findtext(atom + "summary") or ""
        if link.startswith(("http://", "https://")):
            out.append((tx.tidy(title), link, tx.tidy(re.sub(r"<[^>]+>", " ", summary))))
    return out[:40]
