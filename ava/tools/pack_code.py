"""15 encoding and word-puzzle tools."""
import base64
import codecs
import html
import urllib.parse

from ..packbase import pack, text, whole


def caesar(a):
    k = whole(a, "shift", -25, 25)
    return "".join(chr((ord(c) - ord(b) + k) % 26 + ord(b)) if c.isascii() and c.isalpha()
                   and (b := "a" if c.islower() else "A") else c for c in text(a))


def atbash(a):
    out = []
    for c in text(a):
        if c.isascii() and c.isalpha():
            b = "a" if c.islower() else "A"
            c = chr(ord(b) + 25 - (ord(c) - ord(b)))
        out.append(c)
    return "".join(out)


def letters(value):
    return [c for c in value.lower() if c.isalnum()]


S = {"text": "hello world"}
TOOLS = {
    "count_chars": (lambda a: {"characters": len(text(a)), "without_spaces": len("".join(text(a).split())),
                               "words": len(text(a).split())}, "text", S),
    "count_vowels": (lambda a: sum(c in "aeiouAEIOU" for c in text(a)), "text", S),
    "is_palindrome": (lambda a: "yes" if letters(text(a)) == letters(text(a))[::-1] else "no", "text",
                      {"text": "Madam"}),
    "is_anagram": (lambda a: "yes" if sorted(letters(text(a, "first"))) == sorted(letters(text(a, "second")))
                   else "no", "first, second", {"first": "listen", "second": "silent"}),
    "caesar": (caesar, "text, shift", {"text": "abc", "shift": 3}),
    "rot13": (lambda a: codecs.encode(text(a), "rot13"), "text", S),
    "atbash": (atbash, "text", S),
    "base64_encode": (lambda a: base64.b64encode(text(a).encode()).decode(), "text", S),
    "base64_decode": (lambda a: base64.b64decode(text(a)).decode("utf-8", "replace"), "text",
                      {"text": "aGVsbG8="}),
    "hex_encode": (lambda a: text(a).encode().hex(), "text", S),
    "hex_decode": (lambda a: bytes.fromhex(text(a)).decode("utf-8", "replace"), "text", {"text": "6869"}),
    "url_encode": (lambda a: urllib.parse.quote(text(a), safe=""), "text", S),
    "url_decode": (lambda a: urllib.parse.unquote(text(a)), "text", {"text": "a%20b"}),
    "html_escape": (lambda a: html.escape(text(a)), "text", {"text": "<b>"}),
    "html_unescape": (lambda a: html.unescape(text(a)), "text", {"text": "&lt;b&gt;"}),
}
pack(globals(), "pack_code", "Encode and word tools",
     r"base64|encode|decode|cipher|palindrome|anagram|এনকোড|ডিকোড", TOOLS)
