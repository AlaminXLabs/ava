"""Works without any AI model: fixed commands, then answers quoted from stored data."""
import ast
import operator
import re
import time

from . import memorydb
from .cronlib import HOME

MODE = HOME / "mode.txt"
STOP = set("কি কী কে কেন কিভাবে কোথায় কখন কত আমি আমার তুমি তোমার এটা ওটা এই সেই হলো হয় করে করো "
           "বলো দাও আর এবং থেকে সম্পর্কে নিয়ে জন্য the a an is are was of to in on and or what "
           "who how why when where tell me about please".split())
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv}


def data_only():
    try:
        return MODE.read_text().strip() == "data"
    except OSError:
        return False


def calc(text):
    def walk(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](walk(n.left), walk(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -walk(n.operand)
        raise ValueError
    expr = text.translate(str.maketrans("০১২৩৪৫৬৭৮৯×÷", "0123456789*/")).strip(" =?")
    if len(expr) > 100 or not re.fullmatch(r"[\d\s.+\-*/%()]*\d[\d\s.+\-*/%()]*", expr) \
            or not re.search(r"[+\-*/%]", expr):
        return None
    try:
        return "%s = %g" % (expr, walk(ast.parse(expr, mode="eval").body))
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError):
        return None


def words(text):
    found = re.findall(r"[A-Za-z0-9_+#\u0980-\u09ff]+", text.lower())
    return [w for w in found if len(w) > 1 and w not in STOP]


def best_sentences(question, documents, limit=5):
    """documents: [(source, text)] -> the sentences that match the question best."""
    keys = [w[:max(3, len(w) - 2)] for w in words(question)]
    if not keys:
        return []
    need = max(1, (len(keys) + 1) // 2)
    found = {}
    for source, text in documents:
        for s in re.split(r"(?<=[।.!?])\s+|\n+", text):
            s = s.strip()
            if 30 <= len(s) <= 600 and not s.startswith(("http", "URL:")):
                score = sum(k in s.lower() for k in keys)
                if score >= need:
                    found[s] = (score, source)
    top = sorted(found.items(), key=lambda x: -x[1][0])[:limit]
    return [(s, source) for s, (_, source) in top]


def stored(question, who):
    docs = []
    for _, role, text in memorydb.recall(question, who, 40, False):
        if role in ("knowledge", "fact"):
            url = re.search(r"https?://[^\s|]+", text[:400])
            docs.append((url.group(0) if url else "নিজের স্মৃতি", text))
    return docs


def quote(found):
    body = "\n".join("• " + s for s, _ in found)
    sources = []
    for _, source in found:
        if source not in sources:
            sources.append(source)
    return "%s\n\nউৎস: %s" % (body, ", ".join(sources[:3]))


def answer(text, agent):
    t = text.strip()
    low = t.lower()

    def tool(name, args):
        return str(agent._call_tool(name, args))[:3000]

    if low in ("হাই", "হ্যালো", "hi", "hello", "আসসালামু আলাইকুম", "সালাম"):
        return "হ্যালো! এখন AI ছাড়া চলছি। প্রশ্ন করুন, খুঁজতে বা ফাইল দেখতে বলুন।"
    result = calc(t)
    if result:
        return result
    if re.search(r"(সময়|কয়টা বাজে|তারিখ|what time|today's date)", low) and len(t) < 40:
        return time.strftime("এখন %I:%M %p, %d-%m-%Y")
    if t.startswith("$ "):
        return tool("shell", {"command": t[2:]})
    m = re.match(r"(?i)^(?:ফাইল দেখাও|ফাইল লিস্ট|list files|ls)\s*(\S*)$", t)
    if m:
        return tool("files", {"action": "list", "path": m.group(1) or "."})
    m = re.match(r"(?i)^(?:পড়ো|read)\s+(\S+)$", t)
    if m:
        return tool("files", {"action": "read", "path": m.group(1)})
    link = re.search(r"https?://[^\s<>\"']+", t)
    if link:
        if re.search(r"(শেখো|সব আনো|learn)", low):
            return tool("learn", {"target": link.group(0), "count": 100})
        page = tool("web", {"action": "open", "url": link.group(0)}).split("\n\nLINKS:")[0]
        rest = t.replace(link.group(0), "")
        found = best_sentences(rest, [(link.group(0), page)])
        return quote(found) if found else "পেজের শুরুর অংশ:\n" + page[:1500]
    m = re.match(r"(?i)^(?:search\s+(.+)|(.+?)\s+(?:খোঁজো|সার্চ করো))$", t)
    if m:
        return tool("web", {"action": "search", "query": m.group(1) or m.group(2)})
    found = best_sentences(t, stored(t, agent.memory_who))
    if found:
        return "জমা তথ্য থেকে:\n" + quote(found)
    results = tool("web", {"action": "search", "query": t[:200]})
    for url in re.findall(r"https?://[^\s)\]]+", results)[:2]:
        page = tool("web", {"action": "open", "url": url}).split("\n\nLINKS:")[0]
        found = best_sentences(t, [(url, page)])
        if found:
            try:
                from . import knowledge
                knowledge.save("answer | " + url, page[:3300])
            except Exception:
                pass
            return "অনলাইন থেকে:\n" + quote(found)
    return ("এই প্রশ্নের মিল পাওয়া তথ্য পাইনি। AI মডেল ছাড়া নতুন করে ভেবে উত্তর দিতে পারি না।\n"
            + ("\nসার্চে যা এসেছে:\n" + results[:1000] if results else ""))
