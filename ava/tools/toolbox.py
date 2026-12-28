"""Twenty everyday tools in one file."""
import ast
import json
import operator
import re
import secrets
import string
import time
import urllib.parse
import urllib.request
from datetime import date, datetime

from ..cronlib import HOME

NAME = "toolbox"
TOOLSET = "toolbox"
DESCRIPTION = (
    'Everyday tools. args: {"tool": <name>, ...}. Tools: '
    'calc {expr}; unit {value, from, to} (mm cm m km inch ft yard mile g kg lb oz c f); '
    'land {value, from, to} (sqft sqm decimal katha bigha acre); gold {value, from, to} (gram vori ana roti); '
    'emi {amount, rate, months}; percent {value, percent}; split {total, people}; '
    'zakat {amount, nisab}; age {birth: YYYY-MM-DD}; days {from, to}; '
    'expense_add {amount, what}; expense_report {month: YYYY-MM}; '
    'note {do: add|list|find|delete, text, id}; weather {city}; prayer {city, country}; '
    'currency {amount, from, to}; wiki {title, lang}; password {length}; '
    'count {text}; bn_number {text}.'
)
EXPENSES = HOME / "expenses.json"
NOTES = HOME / "notes.json"
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
       ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
LENGTH = {"mm": 0.001, "cm": 0.01, "m": 1, "km": 1000, "inch": 0.0254, "ft": 0.3048,
          "yard": 0.9144, "mile": 1609.344}
WEIGHT = {"g": 1, "kg": 1000, "lb": 453.59237, "oz": 28.349523}
# square feet; katha and bigha differ by district, these are the common Dhaka sizes
LAND = {"sqft": 1, "sqm": 10.7639104, "decimal": 435.6, "katha": 720, "bigha": 14400, "acre": 43560}
GOLD = {"gram": 1, "vori": 11.664, "ana": 0.729, "roti": 0.1215}


def check(args):
    return "safe", "small everyday tool"


def summarize(args):
    return "%s %s" % (args.get("tool", ""), json.dumps(args, ensure_ascii=False)[:300])


def _s(args, key, default=""):
    return str(args.get(key, default)).strip()


def _n(args, key):
    text = _s(args, key).replace(",", "")
    if not text:
        raise ValueError("give " + key)
    return float(text)


def _math(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_math(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        a, b = _math(node.left), _math(node.right)
        if isinstance(node.op, ast.Pow) and (abs(b) > 100 or abs(a) > 1e6):
            raise ValueError("power is too large")
        if abs(a) > 1e100 or abs(b) > 1e100:
            raise ValueError("number is too large")
        return OPS[type(node.op)](a, b)
    raise ValueError("only numbers and + - * / // % **")


def calc(a):
    expr = _s(a, "expr")[:200]
    return "%s = %s" % (expr, _math(ast.parse(expr, mode="eval").body))


def _convert(a, table):
    src, dst = _s(a, "from").lower(), _s(a, "to").lower()
    if src not in table or dst not in table:
        raise ValueError("known units: " + ", ".join(table))
    value = _n(a, "value")
    return "%g %s = %.4f %s" % (value, src, value * table[src] / table[dst], dst)


def unit(a):
    pair = (_s(a, "from").lower(), _s(a, "to").lower())
    if pair == ("c", "f"):
        return "%.2f F" % (_n(a, "value") * 9 / 5 + 32)
    if pair == ("f", "c"):
        return "%.2f C" % ((_n(a, "value") - 32) * 5 / 9)
    return _convert(a, WEIGHT if pair[0] in WEIGHT else LENGTH)


def land(a):
    return _convert(a, LAND) + " (katha and bigha vary by district)"


def gold(a):
    return _convert(a, GOLD)


def emi(a):
    amount, rate, months = _n(a, "amount"), _n(a, "rate") / 1200, int(_n(a, "months"))
    if amount <= 0 or rate < 0 or not 0 < months <= 600:
        raise ValueError("check amount, yearly rate and months (1-600)")
    pay = amount / months if rate == 0 else amount * rate / (1 - (1 + rate) ** -months)
    return "monthly %.2f, total %.2f, interest %.2f" % (pay, pay * months, pay * months - amount)


def percent(a):
    value, p = _n(a, "value"), _n(a, "percent")
    part = value * p / 100
    return "%g%% of %g = %.2f; minus: %.2f; plus: %.2f" % (p, value, part, value - part, value + part)


def split(a):
    total, people = _n(a, "total"), int(_n(a, "people"))
    if people < 1:
        raise ValueError("people must be 1 or more")
    return "each of %d pays %.2f" % (people, total / people)


def zakat(a):
    amount, nisab = _n(a, "amount"), _n(a, "nisab")
    if amount < nisab:
        return "below nisab, no zakat on this amount"
    return "zakat (2.5%%) = %.2f; confirm the nisab and what counts with a scholar" % (amount * 0.025)


def _date(a, key):
    return datetime.strptime(_s(a, key) or date.today().isoformat(), "%Y-%m-%d").date()


def age(a):
    born, now = _date(a, "birth"), date.today()
    if not _s(a, "birth") or born > now:
        raise ValueError("give birth as YYYY-MM-DD")
    months = (now.year - born.year) * 12 + now.month - born.month - (now.day < born.day)
    return "%d years %d months (%d days)" % (months // 12, months % 12, (now - born).days)


def days(a):
    return "%d days" % (_date(a, "to") - _date(a, "from")).days


def _load(path, empty):
    try:
        return json.loads(path.read_text())
    except OSError:
        return empty


def _save(path, data):
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    tmp.replace(path)


def expense_add(a):
    rows = _load(EXPENSES, [])
    rows.append({"date": date.today().isoformat(), "amount": _n(a, "amount"), "what": _s(a, "what")[:100]})
    _save(EXPENSES, rows)
    today = sum(r["amount"] for r in rows if r["date"] == rows[-1]["date"])
    return "added; today's total %.2f" % today


def expense_report(a):
    month = _s(a, "month") or time.strftime("%Y-%m")
    rows = [r for r in _load(EXPENSES, []) if r["date"].startswith(month)]
    lines = ["%s  %.2f  %s" % (r["date"], r["amount"], r["what"]) for r in rows[-40:]]
    return "\n".join(lines + ["%s total: %.2f (%d entries)" % (month, sum(r["amount"] for r in rows), len(rows))])


def note(a):
    notes, do = _load(NOTES, {}), _s(a, "do", "list")
    if do == "add":
        ident = str(max([int(i) for i in notes] or [0]) + 1)
        notes[ident] = _s(a, "text")[:1000]
        _save(NOTES, notes)
        return "saved note " + ident
    if do == "delete":
        if notes.pop(_s(a, "id"), None) is None:
            return "ERROR: no such note"
        _save(NOTES, notes)
        return "deleted"
    want = _s(a, "text").lower() if do == "find" else ""
    return "\n".join("%s. %s" % (i, t) for i, t in notes.items() if want in t.lower())[-4000:] or "(no notes)"


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "AVA/1 (github.com/AlaminXLabs/ava)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read(1000000).decode())


def weather(a):
    city = urllib.parse.quote(_s(a, "city", "Dhaka"))
    found = _get("https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + city).get("results")
    if not found:
        return "ERROR: city not found"
    data = _get("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&timezone=auto&forecast_days=3"
                "&current=temperature_2m,relative_humidity_2m&daily=temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max" % (found[0]["latitude"], found[0]["longitude"]))
    now, d = data["current"], data["daily"]
    lines = ["%s now %s C, humidity %s%%" % (found[0]["name"], now["temperature_2m"], now["relative_humidity_2m"])]
    lines += ["%s: %s to %s C, rain chance %s%%" % row for row in zip(
        d["time"], d["temperature_2m_min"], d["temperature_2m_max"], d["precipitation_probability_max"])]
    return "\n".join(lines)


def prayer(a):
    query = urllib.parse.urlencode({"city": _s(a, "city", "Dhaka"),
                                    "country": _s(a, "country", "Bangladesh"), "method": 1})
    times = _get("https://api.aladhan.com/v1/timingsByCity?" + query)["data"]["timings"]
    return ", ".join("%s %s" % (k, times[k]) for k in ("Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Isha"))


def currency(a):
    src, dst = _s(a, "from", "USD").upper(), _s(a, "to", "BDT").upper()
    if not re.match("^[A-Z]{3}$", src + "") or not re.match("^[A-Z]{3}$", dst):
        raise ValueError("use codes like USD, BDT")
    data = _get("https://open.er-api.com/v6/latest/" + src)
    amount = _n(a, "amount")
    return "%g %s = %.2f %s (rate of %s)" % (amount, src, amount * data["rates"][dst], dst,
                                             data.get("time_last_update_utc", "unknown")[:16])


def wiki(a):
    lang = _s(a, "lang", "bn").lower()
    if not re.match("^[a-z]{2,3}$", lang):
        raise ValueError("lang like bn or en")
    title = urllib.parse.quote(_s(a, "title").replace(" ", "_"), safe="")
    data = _get("https://%s.wikipedia.org/api/rest_v1/page/summary/%s" % (lang, title))
    return ("From Wikipedia (information only): %s\n%s" % (data.get("title", ""), data.get("extract", "")))[:4000]


def password(a):
    length = max(8, min(int(_s(a, "length") or 16), 64))
    letters = string.ascii_letters + string.digits + "!@#$%&*?-_"
    return "".join(secrets.choice(letters) for _ in range(length))


def count(a):
    text = str(a.get("text", ""))
    return "%d words, %d characters, %d lines" % (len(text.split()), len(text), len(text.splitlines()))


def bn_number(a):
    return str(a.get("text", "")).translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))


TOOLS = {f.__name__: f for f in (calc, unit, land, gold, emi, percent, split, zakat, age, days,
                                 expense_add, expense_report, note, weather, prayer, currency,
                                 wiki, password, count, bn_number)}


def run(args, cwd=None):
    tool = TOOLS.get(_s(args, "tool"))
    if not tool:
        return "ERROR: tools are " + ", ".join(TOOLS)
    try:
        return tool(args)
    except (OSError, ValueError, KeyError, TypeError, SyntaxError, ZeroDivisionError,
            OverflowError, IndexError) as e:
        return "ERROR: %s: %s" % (type(e).__name__, str(e)[:200])
