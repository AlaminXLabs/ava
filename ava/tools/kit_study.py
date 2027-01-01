"""Ten study and maths helpers."""
import json
import math
import random

from ..cronlib import HOME

NAME = "kit_study"
TOOLSET = "toolbox"
DATA = HOME / "flashcards.json"


def _num(a, key, default=None):
    value = a.get(key, default)
    if value is None or value == "":
        raise ValueError("missing " + key)
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("bad number for " + key)
    return number


def _whole(a, key, top=10 ** 12):
    number = int(_num(a, key))
    if not 0 < number <= top:
        raise ValueError("%s must be 1 to %d" % (key, top))
    return number


def times_table(a):
    n, upto = _num(a, "number"), int(_num(a, "upto", 10))
    return "\n".join("%g x %d = %g" % (n, i, n * i) for i in range(1, min(max(upto, 1), 100) + 1))


def factors(a):
    n = _whole(a, "number")
    found, rest, p = [], n, 2
    while p * p <= rest:
        while rest % p == 0:
            found.append(p)
            rest //= p
        p += 1
    if rest > 1:
        found.append(rest)
    if found == [n]:
        return "%d is a prime number" % n
    return "%d = %s" % (n, " x ".join(map(str, found)) or "1")


def gcd_lcm(a):
    values = [int(v) for v in a.get("numbers") or []]
    if len(values) < 2 or len(values) > 20 or min(values) <= 0 or max(values) > 10 ** 9:
        raise ValueError("need 2 to 20 positive numbers")
    lcm = 1
    for v in values:
        lcm = lcm * v // math.gcd(lcm, v)
    return "GCD %d | LCM %d" % (math.gcd(*values), lcm)


def number_base(a):
    value = int(str(a.get("value", "")).strip(), int(a.get("base") or 10))
    return "decimal %d | binary %s | octal %s | hex %s" % (
        value, format(value, "b"), format(value, "o"), format(value, "X"))


def quadratic(a):
    x, y, z = _num(a, "a"), _num(a, "b"), _num(a, "c")
    if x == 0:
        raise ValueError("a must not be 0")
    d = y * y - 4 * x * z
    root = math.sqrt(abs(d))
    if d >= 0:
        return "x1 = %g | x2 = %g" % ((-y + root) / (2 * x), (-y - root) / (2 * x))
    return "x = %g +/- %gi" % (-y / (2 * x), abs(root / (2 * x)))


def area(a):
    shape = str(a.get("shape", ""))
    if shape == "circle":
        r = _num(a, "radius")
        return "area %.3f | around %.3f" % (math.pi * r * r, 2 * math.pi * r)
    if shape == "rectangle":
        w, h = _num(a, "width"), _num(a, "height")
        return "area %g | around %g" % (w * h, 2 * (w + h))
    if shape == "triangle":
        return "area %g" % (_num(a, "base") * _num(a, "height") / 2)
    raise ValueError("shape must be circle, rectangle or triangle")


def pythagoras(a):
    if a.get("c") in (None, ""):
        return "c = %.4f" % math.hypot(_num(a, "a"), _num(a, "b"))
    c = _num(a, "c")
    side = _num(a, "a" if a.get("a") not in (None, "") else "b")
    if c <= side:
        raise ValueError("c must be the longest side")
    return "other side = %.4f" % math.sqrt(c * c - side * side)


def marks(a):
    rows = [(str(n), float(got), float(full)) for n, got, full in a.get("subjects") or []]
    if not rows or any(full <= 0 for _, _, full in rows):
        raise ValueError("need subjects: [[name, marks, full marks], ...]")
    lines = ["%s: %g/%g (%.1f%%)" % (n, g, f, g * 100 / f) for n, g, f in rows]
    got, full = sum(r[1] for r in rows), sum(r[2] for r in rows)
    return "\n".join(lines) + "\ntotal %g/%g = %.2f%%" % (got, full, got * 100 / full)


def speed(a):
    have = {k: _num(a, k) for k in ("distance", "speed", "time") if a.get(k) not in (None, "")}
    if len(have) != 2 or min(have.values()) <= 0:
        raise ValueError("give exactly two of distance (km), speed (km/h), time (hours)")
    if "distance" not in have:
        return "distance %g km" % (have["speed"] * have["time"])
    if "speed" not in have:
        return "speed %.2f km/h" % (have["distance"] / have["time"])
    return "time %.2f hours" % (have["distance"] / have["speed"])


def flashcard(a):
    try:
        cards = json.loads(DATA.read_text())
    except (OSError, ValueError):
        cards = {}
    do, front = str(a.get("do", "ask")), str(a.get("front", "")).strip()
    if do == "add":
        if not front or not a.get("back"):
            raise ValueError("need front and back")
        cards[front] = str(a["back"])
    elif do == "delete":
        cards.pop(front, None)
    elif do == "answer":
        return cards.get(front, "no such card")
    else:
        return "Question: " + random.choice(list(cards)) if cards else "no cards yet"
    HOME.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(cards, ensure_ascii=False))
    return "%d cards saved" % len(cards)


TOOLS = {f.__name__: f for f in (times_table, factors, gcd_lcm, number_base, quadratic, area,
                                 pythagoras, marks, speed, flashcard)}
DESCRIPTION = (
    'Study helpers. args: {"tool": <name>, ...}. times_table {number, upto}; factors {number}; '
    'gcd_lcm {numbers}; number_base {value, base}; quadratic {a, b, c}; area {shape: circle|'
    'rectangle|triangle, radius, width, height, base}; pythagoras {a, b, c}; marks {subjects: '
    '[[name, marks, full]]}; speed {two of distance, speed, time}; flashcard {do: add|ask|answer|'
    'delete, front, back}')


def check(args):
    return ("safe", "local helper") if args.get("tool") in TOOLS else ("deny", "unknown tool")


def summarize(args):
    return "kit_study %s" % args.get("tool", "")


def run(args, cwd=None):
    tool = TOOLS.get(args.get("tool"))
    if not tool:
        return "ERROR: unknown tool. Use: " + ", ".join(TOOLS)
    try:
        return tool(args)
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as e:
        return "ERROR: %s" % e
