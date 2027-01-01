"""Unit converters, Bangladeshi units included. One converter for every ordered pair."""

NAME = "convert"
TOOLSET = "toolbox"

# size of each unit in the first unit of its group
GROUPS = {
    "length": {"m": 1, "mm": 0.001, "cm": 0.01, "km": 1000, "inch": 0.0254, "foot": 0.3048,
               "yard": 0.9144, "mile": 1609.344, "nautical_mile": 1852, "hat": 0.4572, "micrometre": 1e-6},
    "weight": {"kg": 1, "mg": 1e-6, "gram": 0.001, "quintal": 100, "tonne": 1000, "ounce": 0.028349523125,
               "pound": 0.45359237, "stone": 6.35029318, "ana": 0.0007289875, "tola": 0.0116638038,
               "seer": 0.93310, "maund": 37.3242},
    "area": {"sqm": 1, "sqcm": 0.0001, "sqkm": 1e6, "sqinch": 0.00064516, "sqft": 0.09290304,
             "sqyard": 0.83612736, "katha": 66.8901888, "bigha": 1337.803776, "shotok": 40.468564224,
             "acre": 4046.8564224, "hectare": 10000},
    "volume": {"litre": 1, "ml": 0.001, "cubic_metre": 1000, "cubic_foot": 28.316846592,
               "cubic_inch": 0.016387064, "us_gallon": 3.785411784, "uk_gallon": 4.54609,
               "pint": 0.473176473, "cup": 0.2365882365, "tablespoon": 0.01478676478},
    "speed": {"mps": 1, "kmph": 1 / 3.6, "mph": 0.44704, "knot": 1852 / 3600, "fps": 0.3048},
    "time": {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800,
             "month": 2629746, "year": 31556952},
    "data": {"byte": 1, "bit": 0.125, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3,
             "tb": 1024 ** 4, "pb": 1024 ** 5},
}


def _maker(rate):
    return lambda value: value * rate


TOOLS = {"%s_to_%s" % (a, b): _maker(sizes[a] / sizes[b])
         for sizes in GROUPS.values() for a in sizes for b in sizes if a != b}

DESCRIPTION = ('Convert units. args: {"tool": "<from>_to_<to>", "value": number}, e.g. katha_to_sqft. Units: '
               + "; ".join("%s: %s" % (k, " ".join(v)) for k, v in GROUPS.items()))

DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def check(args):
    if str(args.get("tool")) not in TOOLS:
        return "deny", "unknown converter; use <from>_to_<to> with units of the same kind"
    return "safe", "only calculates"


def summarize(args):
    return "%s %s" % (args.get("value"), args.get("tool"))


def run(args, cwd=None):
    name = str(args.get("tool"))
    try:
        value = float(str(args.get("value", "")).translate(DIGITS).replace(",", "").strip())
        source, target = name.split("_to_")
        result = TOOLS[name](value)
    except (ValueError, KeyError, OverflowError):
        return 'ERROR: give "tool" as <from>_to_<to> and a number as "value"'
    note = " (কাঠা/বিঘার মাপ এলাকাভেদে ভিন্ন হতে পারে)" if {source, target} & {"katha", "bigha"} else ""
    return "%.12g %s = %.10g %s%s" % (value, source, result, target, note)
