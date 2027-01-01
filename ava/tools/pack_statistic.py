"""15 more statistics and probability tools."""
import math
import statistics

from ..packbase import num, nums, pack, whole


def quartiles(a):
    values = sorted(nums(a))
    half = len(values) // 2
    return {"q1": statistics.median(values[:half]), "q2": statistics.median(values),
            "q3": statistics.median(values[-half:])}


LIST = {"numbers": [2, 4, 8]}

TOOLS = {
    "geometric_mean": (lambda a: math.exp(sum(math.log(x) for x in nums(a)) / len(nums(a))), "numbers (positive)", LIST),
    "harmonic_mean": (lambda a: statistics.harmonic_mean(nums(a)), "numbers", LIST),
    "variance": (lambda a: statistics.pvariance(nums(a)), "numbers", LIST),
    "sample_std_dev": (lambda a: statistics.stdev(nums(a)), "numbers", LIST),
    "value_range": (lambda a: max(nums(a)) - min(nums(a)), "numbers", LIST),
    "quartiles": (quartiles, "numbers", {"numbers": [1, 2, 3, 4, 5]}),
    "weighted_average": (lambda a: sum(x * y for x, y in zip(nums(a, "values"), nums(a, "weights")))
                         / sum(nums(a, "weights")), "values, weights", {"values": [80, 60], "weights": [3, 1]}),
    "z_score": (lambda a: (num(a, "value") - num(a, "mean")) / num(a, "std"), "value, mean, std",
                {"value": 70, "mean": 60, "std": 5}),
    "running_total": (lambda a: [sum(nums(a)[:i + 1]) for i in range(len(nums(a)))], "numbers", LIST),
    "growth_percents": (lambda a: (lambda v: ["%.1f%%" % ((y - x) / x * 100) for x, y in zip(v, v[1:])])(nums(a)),
                        "numbers", LIST),
    "rank_order": (lambda a: (lambda v: [sorted(v, reverse=True).index(x) + 1 for x in v])(nums(a)), "numbers", LIST),
    "outliers": (lambda a: (lambda v, m, s: [x for x in v if s and abs(x - m) > 2 * s])(
        nums(a), statistics.mean(nums(a)), statistics.pstdev(nums(a))), "numbers", LIST),
    "probability": (lambda a: {"chance": num(a, "wanted") / num(a, "total"),
                               "percent": num(a, "wanted") / num(a, "total") * 100}, "wanted, total",
                    {"wanted": 1, "total": 6}),
    "at_least_once": (lambda a: 1 - (1 - num(a, "chance")) ** whole(a, "tries", 1, 100000), "chance (0-1), tries",
                      {"chance": 0.1, "tries": 10}),
    "sample_size": (lambda a: math.ceil(0.9604 / (num(a, "error_percent", 5) / 100) ** 2), "error_percent",
                    {"error_percent": 5}),
}

pack(globals(), "pack_statistic", "Statistics and probability",
     "statistic|probability|variance|mean|পরিসংখ্যান|সম্ভাবনা|গড়", TOOLS)
