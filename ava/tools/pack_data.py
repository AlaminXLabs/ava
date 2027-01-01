"""15 data tools for lists and CSV files."""
import collections
import csv
import math
import statistics

from ..packbase import items, num, nums, pack, safe_path, text, whole


def rows(a):
    path = safe_path(a.get("path"), a.get("_cwd"))
    if path.stat().st_size > 5 * 1024 * 1024:
        raise ValueError("file is larger than 5 MB")
    with open(str(path), newline="", encoding="utf-8-sig", errors="replace") as f:
        return list(csv.DictReader(f))


def table(found):
    if not found:
        return "(no rows)"
    return "\n".join([",".join(found[0])] + [",".join(str(v) for v in r.values()) for r in found[:50]])


def percentile(a):
    values, p = sorted(nums(a)), num(a, "percent")
    if not 0 <= p <= 100:
        raise ValueError("percent is 0 to 100")
    spot = (len(values) - 1) * p / 100
    low = int(spot)
    return values[low] + (values[min(low + 1, len(values) - 1)] - values[low]) * (spot - low)


def pair(a):
    x, y = nums(a, "x"), nums(a, "y")
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("x and y need the same length")
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sxx = sum((v - mx) ** 2 for v in x)
    syy = sum((v - my) ** 2 for v in y)
    sxy = sum((v - mx) * (w - my) for v, w in zip(x, y))
    return mx, my, sxx, syy, sxy


def trend(a):
    mx, my, sxx, _, sxy = pair(a)
    return {"slope": sxy / sxx, "start": my - sxy / sxx * mx}


def by_key(a):
    out = collections.defaultdict(float)
    for r in rows(a):
        out[r[a["key"]]] += num(r, a["value"])
    return dict(out)


def chart(a):
    data = {str(k): num({"v": v}, "v") for k, v in dict(a["data"]).items()}
    top = max(data.values()) or 1
    return "\n".join("%s %s %g" % (k, "#" * int(max(v, 0) / top * 30), v) for k, v in data.items())


SAMPLE = {"path": "sample.csv"}
XY = {"x": [1, 2, 3], "y": [2, 4, 6]}

TOOLS = {
    "csv_preview": (lambda a: table(rows(a)[:10]), "path", SAMPLE),
    "csv_filter": (lambda a: table([r for r in rows(a) if text(a, "has").lower() in str(r[a["column"]]).lower()]),
                   "path, column, has", dict(SAMPLE, column="name", has="a")),
    "csv_sort": (lambda a: table(sorted(rows(a), key=lambda r: num(r, a["column"]), reverse=bool(a.get("reverse")))),
                 "path, column (numbers), reverse", dict(SAMPLE, column="n")),
    "csv_average": (lambda a: statistics.mean(num(r, a["column"]) for r in rows(a)), "path, column",
                    dict(SAMPLE, column="n")),
    "csv_unique": (lambda a: sorted({r[a["column"]] for r in rows(a)}), "path, column", dict(SAMPLE, column="name")),
    "csv_group_total": (by_key, "path, key, value", dict(SAMPLE, key="name", value="n")),
    "list_common": (lambda a: sorted(set(items(a, "first")) & set(items(a, "second"))), "first, second",
                    {"first": ["a", "b"], "second": ["b"]}),
    "list_missing": (lambda a: sorted(set(items(a, "first")) - set(items(a, "second"))), "first, second",
                     {"first": ["a", "b"], "second": ["b"]}),
    "frequency": (lambda a: dict(collections.Counter(items(a)).most_common(30)), "items", {"items": ["a", "a", "b"]}),
    "percentile": (percentile, "numbers, percent", {"numbers": [1, 2, 3, 4], "percent": 50}),
    "correlation": (lambda a: (lambda p: p[4] / math.sqrt(p[2] * p[3]))(pair(a)), "x, y", XY),
    "linear_trend": (trend, "x, y", XY),
    "moving_average": (lambda a: [sum(v[i:i + n]) / n for v, n in [(nums(a), whole(a, "size", 1, 1000))]
                                  for i in range(len(v) - n + 1)], "numbers, size",
                       {"numbers": [1, 2, 3, 4], "size": 2}),
    "normalize": (lambda a: (lambda v: [(x - min(v)) / (max(v) - min(v)) for x in v])(nums(a)), "numbers",
                  {"numbers": [5, 10, 15]}),
    "text_chart": (chart, "data: {label: number}", {"data": {"Jan": 5, "Feb": 9}}),
}

pack(globals(), "pack_data", "Data, lists and CSV",
     "csv|data|chart|average|list|trend|ডাটা|তালিকা|গড়|চার্ট", TOOLS)
