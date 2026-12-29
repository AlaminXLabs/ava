"""Answers quoted from AVA's own index, cross-checked between independent sites (no AI needed)."""
import re

from .. import localsearch
from . import rank
from . import text as tx


def _sentences(body):
    for s in re.split(r"(?<=[।!?])\s+|(?<=\.)\s+(?=[A-Z\u0980-\u09ff\"'])|\n+", body):
        s = s.strip(" -•|\t")
        if 40 <= len(s) <= 420 and not s.startswith("http") and len(tx.tokens(s)) >= 6:
            yield s


def _same(a, b):
    return len(a & b) / float(len(a | b) or 1)


def pick(query, urls, count=5):
    """-> [(sentence, url, supporting sites, numbers differ)]"""
    c = localsearch._db()
    words = rank.correct(c, tx.terms(query))[0]  # same spelling fixes as the search
    pool = []
    for position, url in enumerate(urls[:8]):
        row = c.execute("select title,body from pages where url=?", (url,)).fetchone()
        if not row:
            continue
        for number, sentence in enumerate(list(_sentences(row[1]))[:250]):
            cover = rank.coverage(words, sentence)
            title = rank.coverage(words, row[0])
            if not cover and not (title >= 0.99 and number < 3):
                continue
            score = cover * 10 + title * 3 - position * 0.4 + max(0, 3 - number * 0.3)
            pool.append((score, sentence, url, set(tx.tokens(sentence)) - tx.STOP))
    c.close()
    pool.sort(key=lambda r: -r[0])
    chosen = []
    for score, sentence, url, bag in pool:
        if any(_same(bag, other[3]) > 0.6 for other in chosen):
            continue
        chosen.append((score, sentence, url, bag))
        if len(chosen) >= count:
            break
    out = []
    for _, sentence, url, bag in chosen:
        sites, differ = {rank.host(url)}, False
        numbers = set(re.findall(r"\d+(?:\.\d+)?", tx.normalize(sentence)))
        for _, other, other_url, other_bag in pool:
            if rank.host(other_url) in sites or _same(bag, other_bag) < 0.35:
                continue
            theirs = set(re.findall(r"\d+(?:\.\d+)?", tx.normalize(other)))
            if numbers and theirs and not numbers & theirs:
                differ = True
            else:
                sites.add(rank.host(other_url))
        out.append((sentence, url, len(sites), differ))
    return out


def write(query, urls):
    """A clean, readable answer in the language of the question; empty if nothing matches."""
    found = pick(query, urls)
    if not found:
        return ""
    bn = tx.is_bangla(query)
    used, lines = [], []
    for sentence, url, sites, differ in found:
        if url not in used:
            used.append(url)
        note = ""
        if differ:
            note = " (সংখ্যা নিয়ে উৎসে অমিল)" if bn else " (sources disagree on a number)"
        elif sites > 1:
            note = " (%d টি সাইটে মিলেছে)" % sites if bn else " (matches %d sites)" % sites
        lines.append("• %s [%d]%s" % (sentence, used.index(url) + 1, note))
    head = "পাওয়া তথ্য:" if bn else "What I found:"
    foot = ("উৎস:", "যেখানে মিল লেখা নেই, তা একটি উৎসের কথা; যাচাই করে নিন।") if bn else (
        "Sources:", "Lines without a match note come from one source; please verify them.")
    return "%s\n%s\n\n%s\n%s\n\n%s" % (head, "\n".join(lines), foot[0],
                                       "\n".join("[%d] %s" % (i, u) for i, u in enumerate(used, 1)), foot[1])
