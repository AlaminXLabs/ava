"""Ten household records."""
import datetime
import json

from ..cronlib import HOME

NAME = "kit_home"
TOOLSET = "toolbox"
DATA = HOME / "kit_home.json"


def _load():
    try:
        return json.loads(DATA.read_text())
    except (OSError, ValueError):
        return {}


def _save(data):
    HOME.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(data, ensure_ascii=False))


def _today():
    return str(datetime.date.today())


def _need(a, key):
    value = str(a.get(key, "")).strip()
    if not value:
        raise ValueError("missing " + key)
    return value


def price_log(a):
    data = _load()
    items = data.setdefault("prices", {})
    name = str(a.get("name", "")).strip()
    if a.get("price") not in (None, ""):
        items.setdefault(_need(a, "name"), []).append([_today(), float(a["price"])])
        _save(data)
        return "saved"
    if name:
        return "\n".join("%s: %g" % tuple(r) for r in items.get(name, [])[-10:]) or "no price saved"
    return "\n".join("%s: %g" % (n, v[-1][1]) for n, v in items.items()) or "no price saved"


def warranty(a):
    data = _load()
    items = data.setdefault("warranty", {})
    if a.get("do") == "add":
        until = str(datetime.date.fromisoformat(_need(a, "until")))
        items[_need(a, "name")] = until
        _save(data)
        return "saved until " + until
    today = datetime.date.today()
    return "\n".join("%s: %s (%d days)" % (n, d, (datetime.date.fromisoformat(d) - today).days)
                     for n, d in sorted(items.items(), key=lambda i: i[1])) or "nothing saved"


def lent_item(a):
    data = _load()
    items = data.setdefault("lent", {})
    do = str(a.get("do", "list"))
    if do == "add":
        items[_need(a, "item")] = [_need(a, "person"), _today()]
    elif do == "returned":
        if items.pop(_need(a, "item"), None) is None:
            return "no such item"
    else:
        return "\n".join("%s -> %s since %s" % (k, v[0], v[1]) for k, v in items.items()) or "nothing lent"
    _save(data)
    return "saved"


def meter_units(a):
    data = _load()
    readings = data.setdefault("meter", [])
    if a.get("reading") not in (None, ""):
        now = float(a["reading"])
        if readings and now < readings[-1][1]:
            raise ValueError("reading is lower than the last one (%g)" % readings[-1][1])
        readings.append([_today(), now])
        _save(data)
    if len(readings) < 2:
        return "need two readings"
    used = readings[-1][1] - readings[-2][1]
    text = "%g units from %s to %s" % (used, readings[-2][0], readings[-1][0])
    if a.get("rate") not in (None, ""):
        text += " | about %.2f at %g per unit" % (used * float(a["rate"]), float(a["rate"]))
    return text


def rent(a):
    data = _load()
    paid = data.setdefault("rent", {})
    if a.get("do") == "paid":
        month = str(a.get("month") or _today()[:7])
        paid.setdefault(_need(a, "name"), {})[month] = float(a.get("amount") or 0)
        _save(data)
        return "saved for " + month
    month = str(a.get("month") or _today()[:7])
    return "\n".join("%s: %s" % (n, "paid %g" % m[month] if month in m else "NOT paid")
                     for n, m in paid.items()) or "no tenant saved"


def recipe_scale(a):
    base, wanted = float(a.get("serves") or 0), float(a.get("people") or 0)
    if base <= 0 or wanted <= 0:
        raise ValueError("need serves and people")
    return "\n".join("%s: %g %s" % (n, float(q) * wanted / base, unit)
                     for n, q, unit in a.get("items") or []) or "need items: [[name, amount, unit]]"


def settle_up(a):
    spent = {str(k): float(v) for k, v in (a.get("spent") or {}).items()}
    if len(spent) < 2:
        raise ValueError('need spent: {"Rafi": 500, "Sumi": 100}')
    share = sum(spent.values()) / len(spent)
    owe = sorted([[share - v, n] for n, v in spent.items() if v < share - 0.005], reverse=True)
    get = sorted([[v - share, n] for n, v in spent.items() if v > share + 0.005], reverse=True)
    lines = []
    while owe and get:
        amount = min(owe[0][0], get[0][0])
        lines.append("%s pays %s %.2f" % (owe[0][1], get[0][1], amount))
        owe[0][0] -= amount
        get[0][0] -= amount
        owe = [o for o in owe if o[0] > 0.005]
        get = [g for g in get if g[0] > 0.005]
    return "each share %.2f\n%s" % (share, "\n".join(lines) or "nobody owes anything")


def chores(a):
    people = [str(p) for p in a.get("people") or []]
    jobs = [str(j) for j in a.get("jobs") or []]
    if not people or not jobs:
        raise ValueError("need people and jobs lists")
    week = datetime.date.today().isocalendar()[1]
    return "\n".join("%s: %s" % (job, people[(i + week) % len(people)]) for i, job in enumerate(jobs))


def where_is(a):
    data = _load()
    places = data.setdefault("places", {})
    item = str(a.get("item", "")).strip()
    if a.get("place"):
        places[_need(a, "item")] = str(a["place"])
        _save(data)
        return "saved"
    if item:
        return "\n".join("%s: %s" % kv for kv in places.items() if item.lower() in kv[0].lower()) or "not saved"
    return "\n".join("%s: %s" % kv for kv in places.items()) or "nothing saved"


def milk(a):
    data = _load()
    days = data.setdefault("milk", {})
    if a.get("litres") not in (None, ""):
        day = str(datetime.date.fromisoformat(str(a.get("date") or _today())))
        days[day] = float(a["litres"])
        _save(data)
    month = str(a.get("month") or _today()[:7])
    total = sum(v for d, v in days.items() if d.startswith(month))
    text = "%s: %g litres" % (month, total)
    if a.get("rate") not in (None, ""):
        text += " | bill %.2f" % (total * float(a["rate"]))
    return text


TOOLS = {f.__name__: f for f in (price_log, warranty, lent_item, meter_units, rent, recipe_scale,
                                 settle_up, chores, where_is, milk)}
DESCRIPTION = (
    'Household records. args: {"tool": <name>, ...}. price_log {name, price}; warranty {do: '
    'add|list, name, until}; lent_item {do: add|returned|list, item, person}; meter_units '
    '{reading, rate}; rent {do: paid|list, name, amount, month}; recipe_scale {serves, people, '
    'items: [[name, amount, unit]]}; settle_up {spent: {name: amount}}; chores {people, jobs}; '
    'where_is {item, place}; milk {litres, date, month, rate}')


def check(args):
    return ("safe", "own records") if args.get("tool") in TOOLS else ("deny", "unknown tool")


def summarize(args):
    return "kit_home %s" % args.get("tool", "")


def run(args, cwd=None):
    tool = TOOLS.get(args.get("tool"))
    if not tool:
        return "ERROR: unknown tool. Use: " + ", ".join(TOOLS)
    try:
        return tool(args)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
        return "ERROR: %s" % e
