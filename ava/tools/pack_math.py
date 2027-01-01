"""15 number tools."""
import math
import statistics

from ..packbase import num, nums, pack, whole


def prime(n):
    return n > 1 and all(n % i for i in range(2, math.isqrt(n) + 1))


def next_prime(a):
    n = whole(a, "n", 0, 10 ** 9) + 1
    while not prime(n):
        n += 1
    return n


def primes_upto(a):
    n = whole(a, "n", 2, 20000)
    return [i for i in range(2, n + 1) if prime(i)]


def fibonacci(a):
    x, y = 0, 1
    for _ in range(whole(a, "n", 0, 1000)):
        x, y = y, x + y
    return x


def percent_change(a):
    old = num(a, "old")
    return "%.2f%%" % ((num(a, "new") - old) / abs(old) * 100)


TOOLS = {
    "is_prime": (lambda a: "yes" if prime(whole(a, "n", 0, 10 ** 12)) else "no", "n", {"n": 17}),
    "next_prime": (next_prime, "n", {"n": 10}),
    "primes_upto": (primes_upto, "n", {"n": 30}),
    "fibonacci": (fibonacci, "n", {"n": 10}),
    "factorial": (lambda a: math.factorial(whole(a, "n", 0, 500)), "n", {"n": 5}),
    "combinations": (lambda a: math.comb(whole(a, "n", 0, 1000), whole(a, "r", 0, 1000)), "n, r", {"n": 5, "r": 2}),
    "permutations": (lambda a: math.perm(whole(a, "n", 0, 500), whole(a, "r", 0, 500)), "n, r", {"n": 5, "r": 2}),
    "median": (lambda a: statistics.median(nums(a)), "numbers", {"numbers": [1, 9, 3]}),
    "mode_of": (lambda a: statistics.multimode(nums(a)), "numbers", {"numbers": [1, 2, 2]}),
    "std_dev": (lambda a: statistics.pstdev(nums(a)), "numbers", {"numbers": [2, 4, 4, 4, 5, 5, 7, 9]}),
    "percent_change": (percent_change, "old, new", {"old": 100, "new": 125}),
    "proportion": (lambda a: num(a, "b") * num(a, "c") / num(a, "a"), "a, b, c (a:b = c:?)", {"a": 2, "b": 4, "c": 5}),
    "sum_range": (lambda a: (lambda x, y: (x + y) * (y - x + 1) // 2)(whole(a, "start"), whole(a, "end")),
                  "start, end", {"start": 1, "end": 100}),
    "digit_sum": (lambda a: sum(int(c) for c in str(whole(a, "n", 0, 10 ** 18))), "n", {"n": 1234}),
    "power_mod": (lambda a: pow(whole(a, "base"), whole(a, "exp"), whole(a, "mod", 1)), "base, exp, mod",
                  {"base": 2, "exp": 10, "mod": 1000}),
}
pack(globals(), "pack_math", "Number tools",
     r"prime|fibonacci|factorial|median|percent|মৌলিক|গড়|শতাংশ|হিসাব", TOOLS)
