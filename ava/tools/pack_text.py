"""15 text editing tools."""
import collections
import difflib
import re
import string
import textwrap

from ..packbase import items, pack, text, whole

S = {"text": "one two two\nthree   3 #tag http://a.com"}
TOOLS = {
    "wrap_text": (lambda a: textwrap.fill(text(a), whole(a, "width", 10, 200, 40)), "text, width", S),
    "shorten": (lambda a: textwrap.shorten(text(a), whole(a, "width", 5, 2000, 80), placeholder="..."),
                "text, width", S),
    "extract_numbers": (lambda a: re.findall(r"-?\d+(?:\.\d+)?", text(a)), "text", S),
    "extract_links": (lambda a: re.findall(r"https?://[^\s<>\"']+", text(a)), "text", S),
    "extract_hashtags": (lambda a: re.findall(r"(?<!\w)#[\w\u0980-\u09ff]+", text(a)), "text", S),
    "clean_spaces": (lambda a: "\n".join(" ".join(l.split()) for l in text(a).splitlines()), "text", S),
    "remove_punctuation": (lambda a: text(a).translate(str.maketrans("", "", string.punctuation + "।")), "text", S),
    "number_lines": (lambda a: "\n".join("%d. %s" % (i, l) for i, l in enumerate(text(a).splitlines(), 1)),
                     "text", S),
    "replace_words": (lambda a: text(a).replace(text(a, "old"), str(a.get("new", ""))), "text, old, new",
                      {"text": "a b", "old": "a", "new": "c"}),
    "split_text": (lambda a: "\n".join(text(a).split(str(a.get("by") or ","))), "text, by", {"text": "a,b"}),
    "join_items": (lambda a: str(a.get("with", ", ")).join(items(a)), "items, with", {"items": ["a", "b"]}),
    "top_words": (lambda a: ["%s=%d" % x for x in collections.Counter(text(a).lower().split()).most_common(10)],
                  "text", S),
    "text_diff": (lambda a: "\n".join(difflib.unified_diff(text(a, "first").splitlines(),
                  text(a, "second").splitlines(), lineterm="")) or "same", "first, second",
                  {"first": "a\nb", "second": "a\nc"}),
    "similarity": (lambda a: "%.0f%%" % (100 * difflib.SequenceMatcher(
        None, text(a, "first"), text(a, "second")).ratio()), "first, second", {"first": "cat", "second": "cap"}),
    "reading_time": (lambda a: "%.1f minutes" % (len(text(a).split()) / 180), "text", S),
}
pack(globals(), "pack_text", "Text editing tools",
     r"text|word|line|link|লেখা|শব্দ|লাইন|লিংক", TOOLS)
