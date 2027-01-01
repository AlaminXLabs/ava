"""15 bank and salary tools."""
from ..packbase import num, nums, pack, whole


def dps(a):
    month, n, r = num(a, "monthly"), whole(a, "months", 1, 600), num(a, "rate") / 1200
    total = month * n if not r else month * ((1 + r) ** n - 1) / r * (1 + r)
    return {"paid": month * n, "maturity": total}


def afford(a):
    pay, n, r = num(a, "monthly"), whole(a, "months", 1, 600), num(a, "rate") / 1200
    return pay * n if not r else pay * (1 - (1 + r) ** -n) / r


def flat(a):
    amount, n, rate = num(a, "amount"), whole(a, "months", 2, 600), num(a, "rate")
    pay = amount * (1 + rate * n / 1200) / n
    low, high = 0.0, 1.0
    for _ in range(80):
        mid = (low + high) / 2
        value = pay * (1 - (1 + mid) ** -n) / mid if mid else pay * n
        low, high = (mid, high) if value > amount else (low, mid)
    return {"monthly": pay, "real_yearly_rate": "%.2f%%" % (mid * 1200)}


def cash(a):
    total = sum(num({"v": k}, "v") * num({"v": v}, "v") for k, v in dict(a["notes"]).items())
    return {"total_taka": total}


def change(a):
    left, out = whole(a, "amount", 0, 10 ** 9), {}
    for note in (1000, 500, 200, 100, 50, 20, 10, 5, 2, 1):
        if left >= note:
            out["%d tk" % note], left = left // note, left % note
    return out


def prepay(a):
    left, r, pay = num(a, "balance"), num(a, "rate") / 1200, num(a, "monthly")

    def months(balance):
        n = 0
        while balance > 0.01:
            balance = balance * (1 + r) - pay
            n += 1
            if n > 1200:
                raise ValueError("monthly payment is too small")
        return n
    before, after = months(left), months(max(0, left - num(a, "extra")))
    return {"months_before": before, "months_after": after, "months_saved": before - after}


TOOLS = {
    "dps_maturity": (dps, "monthly, months, rate", {"monthly": 500, "months": 12, "rate": 8}),
    "fdr_interest": (lambda a: {"interest": num(a, "amount") * num(a, "rate") / 1200 * num(a, "months"),
                                "after_tax": num(a, "amount") * num(a, "rate") / 1200 * num(a, "months")
                                * (1 - num(a, "tax", 10) / 100)}, "amount, rate, months, tax",
                     {"amount": 10000, "rate": 9, "months": 12}),
    "loan_afford": (afford, "monthly, months, rate", {"monthly": 1000, "months": 12, "rate": 12}),
    "flat_rate_real": (flat, "amount, rate, months", {"amount": 10000, "rate": 10, "months": 12}),
    "loan_prepay": (prepay, "balance, rate, monthly, extra", {"balance": 10000, "rate": 12, "monthly": 500, "extra": 2000}),
    "inflation_value": (lambda a: num(a, "amount") / (1 + num(a, "rate") / 100) ** num(a, "years"),
                        "amount, rate, years", {"amount": 1000, "rate": 9, "years": 5}),
    "emergency_fund": (lambda a: num(a, "monthly_cost") * num(a, "months", 6), "monthly_cost, months",
                       {"monthly_cost": 15000}),
    "salary_split": (lambda a: {"need_50": num(a, "salary") * .5, "want_30": num(a, "salary") * .3,
                                "save_20": num(a, "salary") * .2}, "salary", {"salary": 30000}),
    "hourly_rate": (lambda a: num(a, "salary") / (num(a, "days", 26) * num(a, "hours", 8)), "salary, days, hours",
                    {"salary": 20800}),
    "yearly_salary": (lambda a: num(a, "monthly") * 12 + num(a, "bonus", 0), "monthly, bonus", {"monthly": 20000}),
    "cash_count": (cash, "notes: {note: count}", {"notes": {"500": 3, "100": 2}}),
    "cash_change": (change, "amount", {"amount": 787}),
    "service_fee": (lambda a: {"fee": num(a, "amount") * num(a, "per_thousand") / 1000,
                               "total": num(a, "amount") * (1 + num(a, "per_thousand") / 1000)},
                    "amount, per_thousand", {"amount": 5000, "per_thousand": 18.5}),
    "money_exchange": (lambda a: num(a, "amount") * num(a, "rate"), "amount, rate", {"amount": 100, "rate": 120}),
    "payback_months": (lambda a: num(a, "cost") / num(a, "monthly_gain"), "cost, monthly_gain",
                       {"cost": 30000, "monthly_gain": 2500}),
}

pack(globals(), "pack_bank", "Bank, loan and salary",
     "dps|fdr|loan|interest|salary|cash|note|ব্যাংক|ঋণ|কিস্তি|বেতন|টাকা|সুদ", TOOLS)
