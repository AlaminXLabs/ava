"""Ten money and business calculators."""
import math
import statistics

NAME = "kit_money"
TOOLSET = "toolbox"
NOTES = (1000, 500, 200, 100, 50, 20, 10, 5, 2, 1)


def _num(a, key, default=None):
    value = a.get(key, default)
    if value is None or value == "":
        raise ValueError("missing " + key)
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("bad number for " + key)
    return number


def _positive(a, key, default=None):
    number = _num(a, key, default)
    if number <= 0:
        raise ValueError(key + " must be more than 0")
    return number


def stats(a):
    values = [float(v) for v in a.get("numbers") or []]
    if not values:
        raise ValueError("need numbers: [..]")
    return "count %d | sum %g | average %.2f | median %g | min %g | max %g" % (
        len(values), sum(values), statistics.fmean(values), statistics.median(values),
        min(values), max(values))


def loan_schedule(a):
    amount, rate, months = _positive(a, "amount"), _num(a, "rate") / 1200, int(_positive(a, "months"))
    if months > 600 or rate < 0:
        raise ValueError("months must be up to 600 and rate not negative")
    pay = amount / months if not rate else amount * rate / (1 - (1 + rate) ** -months)
    lines, left, paid_interest = [], amount, 0.0
    for month in range(1, months + 1):
        interest = left * rate
        left = max(0.0, left - (pay - interest))
        paid_interest += interest
        if month <= 12 or month == months:
            lines.append("%d: interest %.0f, left %.0f" % (month, interest, left))
    return "monthly %.2f | total interest %.2f\n%s" % (pay, paid_interest, "\n".join(lines))


def savings_goal(a):
    goal, monthly, have = _positive(a, "goal"), _positive(a, "monthly"), _num(a, "have", 0)
    months = max(0, math.ceil((goal - have) / monthly))
    return "%d months (%d years %d months)" % (months, months // 12, months % 12)


def overtime_pay(a):
    salary, hours = _positive(a, "salary"), _num(a, "hours")
    per_hour = salary / _positive(a, "month_hours", 208)
    extra = per_hour * _num(a, "times", 2) * hours
    return "hourly %.2f | overtime %.2f | total %.2f" % (per_hour, extra, salary + extra)


def unit_price(a):
    items = [(str(n), float(p) / float(q)) for n, p, q in a.get("items") or [] if float(q) > 0]
    if not items:
        raise ValueError("need items: [[name, price, quantity], ...]")
    items.sort(key=lambda i: i[1])
    return "\n".join("%s: %.3f per unit" % i for i in items) + "\ncheapest: " + items[0][0]


def break_even(a):
    fixed, price, cost = _num(a, "fixed"), _positive(a, "price"), _num(a, "cost")
    if price <= cost:
        raise ValueError("price must be higher than cost")
    units = math.ceil(fixed / (price - cost))
    return "sell %d units (%.2f) to cover costs" % (units, units * price)


def depreciation(a):
    value, rate, years = _positive(a, "value"), _num(a, "rate"), int(_positive(a, "years"))
    if not 0 <= rate <= 100 or years > 100:
        raise ValueError("rate 0 to 100, years up to 100")
    left = value * (1 - rate / 100) ** years
    return "value after %d years %.2f | lost %.2f" % (years, left, value - left)


def cash_count(a):
    notes = {int(k): int(v) for k, v in (a.get("notes") or {}).items()}
    if not notes:
        raise ValueError('need notes: {"1000": 2, "500": 1}')
    lines = ["%d x %d = %d" % (k, v, k * v) for k, v in sorted(notes.items(), reverse=True)]
    return "\n".join(lines) + "\ntotal %d" % sum(k * v for k, v in notes.items())


def change_notes(a):
    amount = int(_positive(a, "amount"))
    parts = []
    for note in NOTES:
        count, amount = divmod(amount, note)
        if count:
            parts.append("%d x %d" % (note, count))
    return ", ".join(parts)


def ratio(a):
    total = _num(a, "total")
    parts = [float(p) for p in a.get("parts") or []]
    if not parts or sum(parts) <= 0 or min(parts) < 0:
        raise ValueError("need parts like [2, 3]")
    return "\n".join("part %g: %.2f" % (p, total * p / sum(parts)) for p in parts)


TOOLS = {f.__name__: f for f in (stats, loan_schedule, savings_goal, overtime_pay, unit_price,
                                 break_even, depreciation, cash_count, change_notes, ratio)}
DESCRIPTION = (
    'Money helpers. args: {"tool": <name>, ...}. stats {numbers}; loan_schedule {amount, rate, '
    'months}; savings_goal {goal, monthly, have}; overtime_pay {salary, hours, month_hours, times}; '
    'unit_price {items: [[name, price, quantity]]}; break_even {fixed, price, cost}; '
    'depreciation {value, rate, years}; cash_count {notes}; change_notes {amount}; '
    'ratio {total, parts}')


def check(args):
    return ("safe", "local calculator") if args.get("tool") in TOOLS else ("deny", "unknown tool")


def summarize(args):
    return "kit_money %s" % args.get("tool", "")


def run(args, cwd=None):
    tool = TOOLS.get(args.get("tool"))
    if not tool:
        return "ERROR: unknown tool. Use: " + ", ".join(TOOLS)
    try:
        return tool(args)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, ZeroDivisionError) as e:
        return "ERROR: %s" % e
