"""Twenty five more everyday tools in one file."""
import hashlib
import json
import os
import random
import re
from datetime import date, datetime, timedelta

from ..cronlib import HOME

NAME = "toolbox2"
TOOLSET = "toolbox"
DESCRIPTION = (
    'More everyday tools. args: {"tool": <name>, ...}. For lists, "do" is add|list|done|delete '
    'with "name", "amount", "date" (YYYY-MM-DD), "text", "id" as needed. Tools: '
    'income_add {amount, what}; balance {month: YYYY-MM}; debt {do, name, amount, text: owe|lent}; '
    'budget {amount (to set), month}; savings {name, amount (to add), target}; '
    'dps {monthly, rate, years}; interest {amount, rate, years, compound: yes|no}; '
    'discount {price, percent}; mess {bazar, meals: {person: count}, paid: {person: taka}}; '
    'fuel {km, mileage, price}; bill {do, name, amount, date}; birthday {do, name, date}; '
    'contact {do, name, text}; shopping {do, text}; habit {do, name}; bmi {kg, cm}; '
    'grade {marks: [..]}; weekday {date}; date_add {date, days}; bn_date {date}; '
    'taka_words {amount}; pick {items: [..]}; teams {names: [..], count}; '
    'big_files {path}; duplicates {path}.'
)
DATA = HOME / "toolbox2.json"
EXPENSES = HOME / "expenses.json"


def check(args):
    return "safe", "small everyday tool"


def summarize(args):
    return "%s %s" % (args.get("tool", ""), json.dumps(args, ensure_ascii=False)[:300])


def _s(a, key, default=""):
    return str(a.get(key, default)).strip()


def _n(a, key, default=""):
    text = _s(a, key, default).replace(",", "")
    if not text:
        raise ValueError("give " + key)
    return float(text)


def _date(a, key="date"):
    return datetime.strptime(_s(a, key) or date.today().isoformat(), "%Y-%m-%d").date()


def _load(path, empty):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return empty


def _save(path, data):
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    tmp.replace(path)


def _records(a, kind, fields):
    """One shared add / list / done / delete for every kind of list."""
    data = _load(DATA, {})
    rows = data.get(kind, [])
    do = _s(a, "do", "list")
    if do == "add":
        row = {"id": max([r["id"] for r in rows] or [0]) + 1, "done": False}
        for f in fields:
            row[f] = _s(a, f)[:200]
        if not any(row[f] for f in fields):
            raise ValueError("give " + ", ".join(fields))
        rows.append(row)
    elif do in ("done", "delete"):
        hit = [r for r in rows if str(r["id"]) == _s(a, "id")]
        if not hit:
            return "ERROR: no such id"
        if do == "delete":
            rows.remove(hit[0])
        else:
            hit[0]["done"] = True
    if do != "list":
        data[kind] = rows
        _save(DATA, data)
    lines = ["%d. %s%s" % (r["id"], " | ".join(str(r.get(f, "")) for f in fields),
                           " (done)" if r["done"] else "") for r in rows]
    return "\n".join(lines[-50:]) or "(empty)"


def income_add(a):
    data = _load(DATA, {})
    row = {"date": date.today().isoformat(), "amount": _n(a, "amount"), "what": _s(a, "what")[:100]}
    data.setdefault("income", []).append(row)
    _save(DATA, data)
    return "income added: %.2f" % row["amount"]


def _month_total(rows, month):
    return sum(r["amount"] for r in rows if r["date"].startswith(month))


def balance(a):
    month = _s(a, "month") or date.today().strftime("%Y-%m")
    got = _month_total(_load(DATA, {}).get("income", []), month)
    spent = _month_total(_load(EXPENSES, []), month)
    return "%s: income %.2f, expense %.2f, left %.2f" % (month, got, spent, got - spent)


def debt(a):
    out = _records(a, "debt", ("name", "amount", "text"))
    rows = [r for r in _load(DATA, {}).get("debt", []) if not r["done"]]
    sums = {k: sum(float(r["amount"] or 0) for r in rows if r["text"] == k) for k in ("owe", "lent")}
    return "%s\nI owe %.2f; others owe me %.2f" % (out, sums["owe"], sums["lent"])


def budget(a):
    data = _load(DATA, {})
    if _s(a, "amount"):
        data["budget"] = _n(a, "amount")
        _save(DATA, data)
    limit = data.get("budget")
    if limit is None:
        return "no budget set yet; give amount"
    month = _s(a, "month") or date.today().strftime("%Y-%m")
    spent = _month_total(_load(EXPENSES, []), month)
    return "budget %.2f, spent %.2f, left %.2f" % (limit, spent, limit - spent)


def savings(a):
    data = _load(DATA, {})
    goals = data.setdefault("savings", {})
    name = _s(a, "name")
    if name:
        goal = goals.setdefault(name[:60], {"saved": 0, "target": 0})
        if _s(a, "target"):
            goal["target"] = _n(a, "target")
        if _s(a, "amount"):
            goal["saved"] += _n(a, "amount")
        _save(DATA, data)
    return "\n".join("%s: %.2f of %.2f" % (k, g["saved"], g["target"])
                     for k, g in goals.items()) or "(no goals)"


def dps(a):
    monthly, rate, years = _n(a, "monthly"), _n(a, "rate") / 1200, _n(a, "years")
    months = int(years * 12)
    if not 0 < months <= 600 or rate < 0:
        raise ValueError("check years and rate")
    total = sum(monthly * (1 + rate) ** k for k in range(1, months + 1))
    return "deposit %.2f, about %.2f at the end (before tax; banks differ)" % (monthly * months, total)


def interest(a):
    p, r, t = _n(a, "amount"), _n(a, "rate") / 100, _n(a, "years")
    if not 0 <= t <= 100 or not 0 <= r <= 10:
        raise ValueError("check rate and years")
    extra = p * ((1 + r) ** t - 1) if _s(a, "compound").lower() == "yes" else p * r * t
    return "interest %.2f, total %.2f" % (extra, p + extra)


def discount(a):
    price, p = _n(a, "price"), _n(a, "percent")
    return "you save %.2f, you pay %.2f" % (price * p / 100, price * (1 - p / 100))


def mess(a):
    bazar, meals, paid = _n(a, "bazar"), a.get("meals") or {}, a.get("paid") or {}
    total = sum(float(v) for v in meals.values())
    if total <= 0:
        raise ValueError('give meals like {"Rahim": 40}')
    rate = bazar / total
    lines = ["meal rate %.2f" % rate]
    for name, count in meals.items():
        rest = float(paid.get(name, 0)) - rate * float(count)
        lines.append("%s: %s %.2f" % (name, "gets" if rest >= 0 else "gives", abs(rest)))
    return "\n".join(lines)


def fuel(a):
    km, mileage, price = _n(a, "km"), _n(a, "mileage"), _n(a, "price")
    if mileage <= 0:
        raise ValueError("mileage is km per litre")
    return "%.2f litre, cost %.2f" % (km / mileage, km / mileage * price)


def bill(a):
    return _records(a, "bill", ("name", "amount", "date"))


def birthday(a):
    if _s(a, "do") == "add":
        if not _s(a, "date"):
            raise ValueError("give date as YYYY-MM-DD")
        _date(a)
    out = _records(a, "birthday", ("name", "date"))
    today, soon = date.today(), []
    for r in _load(DATA, {}).get("birthday", []):
        born = datetime.strptime(r["date"], "%Y-%m-%d").date()
        for year in (today.year, today.year + 1):
            try:
                day = born.replace(year=year)
            except ValueError:  # 29 February
                day = date(year, 3, 1)
            if day >= today:
                soon.append(((day - today).days, r["name"]))
                break
    nearest = ", ".join("%s in %d days" % (n, d) for d, n in sorted(soon)[:5])
    return "%s\nnext: %s" % (out, nearest or "none")


def contact(a):
    return _records(a, "contact", ("name", "text"))


def shopping(a):
    return _records(a, "shopping", ("text",))


def habit(a):
    data = _load(DATA, {})
    habits = data.setdefault("habit", {})
    name, do = _s(a, "name")[:60], _s(a, "do", "list")
    if do in ("add", "done") and name:
        days = set(habits.get(name, []))
        if do == "done":
            days.add(date.today().isoformat())
        habits[name] = sorted(days)[-400:]
        _save(DATA, data)
    elif do == "delete" and habits.pop(name, None) is not None:
        _save(DATA, data)
    lines = []
    for key, days in habits.items():
        day, streak = date.today(), 0
        if day.isoformat() not in days:
            day -= timedelta(1)
        while day.isoformat() in days:
            day, streak = day - timedelta(1), streak + 1
        lines.append("%s: %d days in a row, %d total" % (key, streak, len(days)))
    return "\n".join(lines) or "(no habits)"


def bmi(a):
    kg, cm = _n(a, "kg"), _n(a, "cm")
    if not (20 <= kg <= 300 and 90 <= cm <= 250):
        raise ValueError("adult weight in kg and height in cm")
    value = kg / (cm / 100) ** 2
    band = "under" if value < 18.5 else "normal" if value < 25 else "over" if value < 30 else "high"
    return "BMI %.1f (%s range, adults only; a doctor can judge better)" % (value, band)


def grade(a):
    steps = ((80, "A+", 5), (70, "A", 4), (60, "A-", 3.5), (50, "B", 3), (40, "C", 2), (33, "D", 1))
    marks = [float(m) for m in a.get("marks") or []]
    if not marks:
        raise ValueError("give marks as a list")
    got = [next(((g, p) for low, g, p in steps if m >= low), ("F", 0)) for m in marks]
    gpa = 0 if any(p == 0 for _, p in got) else sum(p for _, p in got) / len(got)
    return "%s; GPA %.2f (4th subject rule not counted)" % (", ".join(g for g, _ in got), gpa)


DAYS = ["সোমবার", "মঙ্গলবার", "বুধবার", "বৃহস্পতিবার", "শুক্রবার", "শনিবার", "রবিবার"]
MONTHS = ["বৈশাখ", "জ্যৈষ্ঠ", "আষাঢ়", "শ্রাবণ", "ভাদ্র", "আশ্বিন", "কার্তিক",
          "অগ্রহায়ণ", "পৌষ", "মাঘ", "ফাল্গুন", "চৈত্র"]


def weekday(a):
    day = _date(a)
    return "%s: %s" % (day, DAYS[day.weekday()])


def date_add(a):
    day = _date(a) + timedelta(int(_n(a, "days")))
    return "%s (%s)" % (day, DAYS[day.weekday()])


def bn_date(a):
    day = _date(a)
    first = day.year if day >= date(day.year, 4, 14) else day.year - 1
    left = (day - date(first, 4, 14)).days
    leap = (date(first + 1, 3, 1) - date(first + 1, 2, 1)).days == 29
    lengths = [31] * 6 + [30] * 4 + [30 if leap else 29, 30]
    month = 0
    while left >= lengths[month]:
        left, month = left - lengths[month], month + 1
    text = "%d %s %d" % (left + 1, MONTHS[month], first - 593)
    return text.translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))


WORDS = ("শূন্য এক দুই তিন চার পাঁচ ছয় সাত আট নয় দশ এগারো বারো তেরো চৌদ্দ পনেরো ষোলো সতেরো "
         "আঠারো উনিশ বিশ একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আটাশ উনত্রিশ ত্রিশ একত্রিশ "
         "বত্রিশ তেত্রিশ চৌত্রিশ পঁয়ত্রিশ ছত্রিশ সাঁইত্রিশ আটত্রিশ উনচল্লিশ চল্লিশ একচল্লিশ "
         "বিয়াল্লিশ তেতাল্লিশ চুয়াল্লিশ পঁয়তাল্লিশ ছেচল্লিশ সাতচল্লিশ আটচল্লিশ উনপঞ্চাশ পঞ্চাশ "
         "একান্ন বায়ান্ন তিপ্পান্ন চুয়ান্ন পঞ্চান্ন ছাপ্পান্ন সাতান্ন আটান্ন উনষাট ষাট একষট্টি "
         "বাষট্টি তেষট্টি চৌষট্টি পঁয়ষট্টি ছেষট্টি সাতষট্টি আটষট্টি উনসত্তর সত্তর একাত্তর বাহাত্তর "
         "তিয়াত্তর চুয়াত্তর পঁচাত্তর ছিয়াত্তর সাতাত্তর আটাত্তর উনআশি আশি একাশি বিরাশি তিরাশি "
         "চুরাশি পঁচাশি ছিয়াশি সাতাশি আটাশি উননব্বই নব্বই একানব্বই বিরানব্বই তিরানব্বই চুরানব্বই "
         "পঁচানব্বই ছিয়ানব্বই সাতানব্বই আটানব্বই নিরানব্বই").split()


def _say(n):
    parts = []
    if n >= 10000000:
        parts.append(_say(n // 10000000) + " কোটি")
        n %= 10000000
    for size, word in ((100000, "লক্ষ"), (1000, "হাজার"), (100, "শত")):
        if n >= size:
            parts.append(WORDS[n // size] + " " + word)
            n %= size
    if n:
        parts.append(WORDS[n])
    return " ".join(parts)


def taka_words(a):
    n = int(_n(a, "amount"))
    if not 0 <= n < 10 ** 12:
        raise ValueError("amount is out of range")
    return (_say(n) or WORDS[0]) + " টাকা মাত্র"


def pick(a):
    items = a.get("items") or []
    if not items:
        raise ValueError("give items as a list")
    return str(random.choice(items))


def teams(a):
    names, count = list(a.get("names") or []), int(_n(a, "count", "2"))
    if not 2 <= count <= len(names):
        raise ValueError("need at least as many names as teams")
    random.shuffle(names)
    return "\n".join("team %d: %s" % (i + 1, ", ".join(map(str, names[i::count]))) for i in range(count))


def _files(a):
    """Ordinary files under the phone storage or home; hidden ones are never looked at."""
    top = os.path.realpath(os.path.expanduser(_s(a, "path") or "/storage/emulated/0/Download"))
    home = os.path.realpath(os.path.expanduser("~"))
    for base in (home, os.path.realpath("/storage/emulated/0")):
        if top == base or top.startswith(base + os.sep):
            break
    else:
        raise ValueError("only home or phone storage")
    if any(p.startswith(".") for p in top[len(base):].split(os.sep)) or not os.path.isdir(top):
        raise ValueError("not a normal folder")
    seen = 0
    for folder, subs, names in os.walk(top):
        subs[:] = [d for d in subs if not d.startswith(".")]
        for name in names:
            path = os.path.join(folder, name)
            if name.startswith(".") or os.path.islink(path) or not os.path.isfile(path):
                continue
            seen += 1
            if seen > 5000:
                return
            yield path, os.path.getsize(path)


def big_files(a):
    rows = sorted(_files(a), key=lambda r: -r[1])[:15]
    return "\n".join("%.1f MB  %s" % (size / 1048576, path) for path, size in rows) or "(no files)"


def duplicates(a):
    sizes, same = {}, {}
    for path, size in _files(a):
        if 0 < size <= 30 * 1048576:
            sizes.setdefault(size, []).append(path)
    for paths in (p for p in sizes.values() if len(p) > 1):
        for path in paths:
            with open(path, "rb") as f:
                same.setdefault(hashlib.sha256(f.read()).hexdigest(), []).append(path)
    groups = ["\n".join(p) for p in same.values() if len(p) > 1]
    return "\n\n".join(groups[:15]) or "no duplicate files"


TOOLS = {f.__name__: f for f in (
    income_add, balance, debt, budget, savings, dps, interest, discount, mess, fuel, bill,
    birthday, contact, shopping, habit, bmi, grade, weekday, date_add, bn_date, taka_words,
    pick, teams, big_files, duplicates)}


def run(args, cwd=None):
    tool = TOOLS.get(_s(args, "tool"))
    if not tool:
        return "ERROR: tools are " + ", ".join(TOOLS)
    try:
        return tool(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError,
            ZeroDivisionError, OverflowError) as e:
        return "ERROR: %s: %s" % (type(e).__name__, str(e)[:200])
