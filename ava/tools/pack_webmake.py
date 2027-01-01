"""15 small website helpers. They only write text."""
import html
import re
import urllib.parse

from ..packbase import items, num, pack, text, whole


def esc(a, key="text"):
    return html.escape(text(a, key))


def page(a):
    return ("<!doctype html>\n<meta charset=\"utf-8\">\n<meta name=\"viewport\" content=\"width=device-width,"
            "initial-scale=1\">\n<title>%s</title>\n<body style=\"font-family:sans-serif;margin:16px\">\n"
            "<h1>%s</h1>\n</body>" % (esc(a, "title"), esc(a, "title")))


def table(a):
    return "<table border=\"1\">\n%s\n</table>" % "\n".join(
        "<tr>%s</tr>" % "".join("<td>%s</td>" % html.escape(str(c)) for c in row) for row in a["rows"])


CRON = ("minute", "hour", "day of month", "month", "weekday")


def cron(a):
    parts = text(a, "expression").split()
    if len(parts) != 5:
        raise ValueError("five parts are needed")
    return {n: "every" if p == "*" else ("every " + p[2:] if p.startswith("*/") else p) for n, p in zip(CRON, parts)}


TOOLS = {
    "html_page": (page, "title", {"title": "দোকান"}),
    "html_table": (table, "rows", {"rows": [["a", 1], ["b", 2]]}),
    "html_list": (lambda a: "<ul>\n%s\n</ul>" % "\n".join("<li>%s</li>" % html.escape(i) for i in items(a)), "items",
                  {"items": ["a", "b"]}),
    "html_form": (lambda a: "<form>\n%s\n<button>পাঠান</button>\n</form>" % "\n".join(
        "<label>%s <input name=\"f%d\"></label><br>" % (html.escape(f), i) for i, f in enumerate(items(a, "fields"))),
        "fields", {"fields": ["নাম", "ফোন"]}),
    "html_link": (lambda a: "<a href=\"%s\">%s</a>" % (esc(a, "url"), esc(a)), "url, text",
                  {"url": "https://example.com", "text": "দেখুন"}),
    "meta_tags": (lambda a: "<meta name=\"description\" content=\"%s\">\n<meta property=\"og:title\" content=\"%s\">" % (
        esc(a, "description"), esc(a, "title")), "title, description", {"title": "a", "description": "b"}),
    "css_center": (lambda a: "display:flex;align-items:center;justify-content:center;min-height:100vh;", "", {}),
    "css_grid": (lambda a: "display:grid;gap:%dpx;grid-template-columns:repeat(auto-fill,minmax(%dpx,1fr));" % (
        whole(a, "gap", 0, 100, 12), whole(a, "min", 50, 1000, 160)), "gap, min", {}),
    "css_gradient": (lambda a: "background:linear-gradient(%ddeg,%s,%s);" % (
        whole(a, "angle", 0, 360, 135), text(a, "first"), text(a, "second")), "first, second, angle",
        {"first": "#123456", "second": "#654321"}),
    "css_media": (lambda a: "@media (max-width:%dpx) {\n  body { font-size: 16px; }\n}" % whole(a, "width", 200, 3000, 600),
                  "width", {}),
    "url_build": (lambda a: text(a, "base") + "?" + urllib.parse.urlencode(dict(a["params"])), "base, params",
                  {"base": "https://example.com/s", "params": {"q": "চা"}}),
    "whatsapp_link": (lambda a: "https://wa.me/%s?text=%s" % (re.sub(r"\D", "", text(a, "number")),
                                                            urllib.parse.quote(text(a))), "number, text",
                      {"number": "8801711111111", "text": "Hi"}),
    "robots_txt": (lambda a: "User-agent: *\nDisallow: %s\n" % (a.get("block") or ""), "block", {}),
    "cron_explain": (cron, "expression", {"expression": "*/5 9 * * 1"}),
    "rem_size": (lambda a: num(a, "px") / num(a, "base", 16), "px, base", {"px": 24}),
}

pack(globals(), "pack_webmake", "Website helpers", "html|css|website|web page|link|ওয়েবসাইট|পেজ|লিংক", TOOLS)
