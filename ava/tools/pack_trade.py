"""15 business money tools."""
from ..packbase import num, pack, whole


def pct(a, key):
    return num(a, key) / 100


def compound(a):
    n = whole(a, "times", 1, 365, 1)
    total = num(a, "amount") * (1 + pct(a, "rate") / n) ** (n * num(a, "years"))
    return {"total": total, "interest": total - num(a, "amount")}


def monthly_saving(a):
    month, n, r = num(a, "monthly"), whole(a, "months", 1, 600), pct(a, "rate") / 12
    total = month * n if r == 0 else month * ((1 + r) ** n - 1) / r * (1 + r)
    return {"paid": month * n, "total": total, "profit": total - month * n}


TOOLS = {
    "simple_interest": (lambda a: num(a, "amount") * pct(a, "rate") * num(a, "years"), "amount, rate, years",
                        {"amount": 1000, "rate": 10, "years": 2}),
    "compound_interest": (compound, "amount, rate, years, times", {"amount": 1000, "rate": 10, "years": 2}),
    "monthly_saving": (monthly_saving, "monthly, months, rate", {"monthly": 1000, "months": 12, "rate": 9}),
    "profit_margin": (lambda a: "%.2f%%" % ((num(a, "price") - num(a, "cost")) / num(a, "price") * 100),
                      "price, cost", {"price": 120, "cost": 90}),
    "markup_price": (lambda a: num(a, "cost") * (1 + pct(a, "percent")), "cost, percent", {"cost": 100, "percent": 20}),
    "discount": (lambda a: {"save": num(a, "price") * pct(a, "percent"),
                            "pay": num(a, "price") * (1 - pct(a, "percent"))}, "price, percent",
                 {"price": 500, "percent": 10}),
    "bill_split": (lambda a: num(a, "bill") * (1 + num(a, "tip", 0) / 100) / whole(a, "people", 1, 1000),
                   "bill, people, tip", {"bill": 900, "people": 3}),
    "future_price": (lambda a: num(a, "price") * (1 + pct(a, "inflation")) ** num(a, "years"),
                     "price, inflation, years", {"price": 100, "inflation": 9, "years": 2}),
    "return_on_investment": (lambda a: "%.2f%%" % ((num(a, "got") - num(a, "put")) / num(a, "put") * 100),
                             "put, got", {"put": 100, "got": 150}),
    "double_years": (lambda a: 72 / num(a, "rate"), "rate", {"rate": 9}),
    "yearly_growth": (lambda a: "%.2f%%" % (((num(a, "end") / num(a, "start")) ** (1 / num(a, "years")) - 1) * 100),
                      "start, end, years", {"start": 100, "end": 121, "years": 2}),
    "add_tax": (lambda a: {"tax": num(a, "price") * pct(a, "rate"), "total": num(a, "price") * (1 + pct(a, "rate"))},
                "price, rate", {"price": 100, "rate": 15}),
    "remove_tax": (lambda a: {"price": num(a, "total") / (1 + pct(a, "rate"))}, "total, rate",
                   {"total": 115, "rate": 15}),
    "commission": (lambda a: num(a, "sales") * pct(a, "rate"), "sales, rate", {"sales": 5000, "rate": 2}),
    "daily_earning": (lambda a: {"per_day": num(a, "monthly") / num(a, "days", 26),
                                 "per_year": num(a, "monthly") * 12}, "monthly, days", {"monthly": 26000}),
}
pack(globals(), "pack_trade", "Business money tools",
     r"interest|profit|discount|tax|price|save|সুদ|লাভ|ছাড়|ভ্যাট|দাম|সঞ্চয়", TOOLS)
