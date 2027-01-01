"""15 school maths and study tools."""
import datetime as dt
import math
from fractions import Fraction

from ..packbase import date, items, num, nums, pack, whole

GRADES = ((80, "A+", 5), (70, "A", 4), (60, "A-", 3.5), (50, "B", 3), (40, "C", 2), (33, "D", 1), (0, "F", 0))


def grade(a):
    mark = num(a, "mark")
    for low, name, point in GRADES:
        if mark >= low:
            return {"grade": name, "point": point}
    raise ValueError("mark cannot be negative")


def gpa(a):
    points = [grade({"mark": m})["point"] for m in nums(a, "marks")]
    return 0.0 if 0 in points else sum(points) / len(points)


def two(a):
    a1, b1, c1, a2, b2, c2 = (num(a, k) for k in ("a1", "b1", "c1", "a2", "b2", "c2"))
    d = a1 * b2 - a2 * b1
    if not d:
        raise ValueError("no single answer")
    return {"x": (c1 * b2 - c2 * b1) / d, "y": (a1 * c2 - a2 * c1) / d}


def fraction(a):
    x, y = Fraction(str(a["first"])), Fraction(str(a["second"]))
    return {"add": str(x + y), "subtract": str(x - y), "multiply": str(x * y),
            "divide": str(x / y) if y else "not possible"}


def revision(a):
    start = date(a, "studied")
    return [str(start + dt.timedelta(days=d)) for d in (1, 3, 7, 15, 30)]


def plan(a):
    chapters, days = items(a, "chapters"), whole(a, "days", 1, 365)
    size = math.ceil(len(chapters) / days)
    return {"day %d" % (i // size + 1): ", ".join(chapters[i:i + size]) for i in range(0, len(chapters), size)}


TOOLS = {
    "ssc_grade": (grade, "mark (out of 100)", {"mark": 74}),
    "ssc_gpa": (gpa, "marks (no optional subject rule)", {"marks": [80, 72, 65]}),
    "average_needed": (lambda a: (num(a, "target") * (len(nums(a, "done")) + num(a, "left")) - sum(nums(a, "done")))
                       / num(a, "left"), "target, done, left", {"target": 70, "done": [60, 65], "left": 2}),
    "linear_solve": (lambda a: (num(a, "c") - num(a, "b")) / num(a, "a"), "a, b, c (ax+b=c)", {"a": 2, "b": 3, "c": 11}),
    "two_equations": (two, "a1,b1,c1,a2,b2,c2", {"a1": 1, "b1": 1, "c1": 5, "a2": 1, "b2": -1, "c2": 1}),
    "fraction_math": (fraction, "first, second (like 3/4)", {"first": "3/4", "second": "1/6"}),
    "circle": (lambda a: {"area": math.pi * num(a, "radius") ** 2, "around": 2 * math.pi * num(a, "radius")},
               "radius", {"radius": 7}),
    "triangle_type": (lambda a: (lambda s: "not a triangle" if s[0] + s[1] <= s[2] else
                                 ("equilateral" if s[0] == s[2] else "isosceles" if len(set(s)) == 2 else "scalene")
                                 + (", right angle" if abs(s[0] ** 2 + s[1] ** 2 - s[2] ** 2) < 1e-9 else ""))(
        sorted(nums(a, "sides"))), "sides", {"sides": [3, 4, 5]}),
    "log_value": (lambda a: math.log(num(a, "number"), num(a, "base", 10)), "number, base", {"number": 1000}),
    "power_root": (lambda a: num(a, "number") ** (1 / num(a, "root", 2)), "number, root", {"number": 144}),
    "trig_values": (lambda a: {k: f(math.radians(num(a, "degree"))) for k, f in
                               (("sin", math.sin), ("cos", math.cos), ("tan", math.tan))}, "degree", {"degree": 30}),
    "arithmetic_series": (lambda a: {"last": num(a, "first") + (num(a, "terms") - 1) * num(a, "step"),
                                     "sum": num(a, "terms") / 2 * (2 * num(a, "first") + (num(a, "terms") - 1)
                                                                   * num(a, "step"))},
                          "first, step, terms", {"first": 1, "step": 1, "terms": 100}),
    "revision_dates": (revision, "studied (YYYY-MM-DD)", {"studied": "2026-01-01"}),
    "study_plan": (plan, "chapters, days", {"chapters": ["1", "2", "3", "4", "5"], "days": 3}),
    "typing_speed": (lambda a: {"wpm": num(a, "characters") / 5 / (num(a, "seconds") / 60)}, "characters, seconds",
                     {"characters": 300, "seconds": 60}),
}

pack(globals(), "pack_school", "School maths and study",
     "grade|gpa|equation|fraction|study|exam|অংক|গণিত|সমীকরণ|পড়া|পরীক্ষা|নম্বর|ভগ্নাংশ", TOOLS)
