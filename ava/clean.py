"""Removes garbled characters and markdown decoration from replies."""
import re

# Bengali, plain keyboard characters, danda, quotes, dashes, taka and emoji are kept
BAD = re.compile(u"[^\u0980-\u09ff\u200c\u200d\x20-\x7e\n\t\u0964\u0965\u2018\u2019\u201c\u201d"
                 u"\u2013\u2014\u2022\u2026\u00d7\u00f7\u00b0\u2192\u2300-\u27bf\ufe0f"
                 u"\U0001f300-\U0001faff]")


def clean(text, asked=""):
    """-> (clean text, how many foreign characters were removed). Code blocks stay."""
    removed = [0]

    def drop(m):
        if m.group(0) in asked:
            return m.group(0)
        removed[0] += 1
        return ""
    parts = str(text).split("```")
    for i in range(0, len(parts), 2):
        s = BAD.sub(drop, parts[i])
        s = s.replace("**", "").replace("`", "")
        s = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", s)
        s = re.sub(r"(?m)^(\s*)[*+]\s+", "\\1• ", s)
        s = re.sub(r"(?m)^\s*([-*_=]\s*){3,}$", "", s)
        parts[i] = re.sub(r"\n{3,}", "\n\n", s)
    return "```".join(parts).strip(), removed[0]
