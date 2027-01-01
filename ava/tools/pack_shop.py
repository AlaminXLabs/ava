"""15 shop and business tools."""
from ..packbase import items, num, nums, pack


def invoice(a):
    rows = [(str(n), num({"v": q}, "v"), num({"v": p}, "v")) for n, q, p in a["items"]]
    lines = ["%s: %g x %g = %g" % (n, q, p, q * p) for n, q, p in rows]
    return "\n".join(lines + ["Total: %g" % sum(q * p for _, q, p in rows)])


def average_cost(a):
    rows = [(num({"v": q}, "v"), num({"v": p}, "v")) for q, p in a["lots"]]
    count = sum(q for q, _ in rows)
    return {"quantity": count, "average_price": sum(q * p for q, p in rows) / count}


def chain(a):
    price = num(a, "price")
    for percent in nums(a, "percents"):
        price *= 1 - percent / 100
    return price


def shares(a):
    money = {str(k): num({"v": v}, "v") for k, v in dict(a["invested"]).items()}
    total = sum(money.values())
    return {k: num(a, "profit") * v / total for k, v in money.items()}


TOOLS = {
    "invoice_total": (invoice, "items: [[name, qty, price]]", {"items": [["rice", 2, 70], ["oil", 1, 190]]}),
    "average_cost": (average_cost, "lots: [[qty, price]]", {"lots": [[10, 50], [20, 65]]}),
    "discount_chain": (chain, "price, percents", {"price": 1000, "percents": [10, 5]}),
    "partner_shares": (shares, "profit, invested: {name: money}", {"profit": 9000, "invested": {"a": 1, "b": 2}}),
    "cost_per_piece": (lambda a: (num(a, "total") + num(a, "extra", 0)) / num(a, "pieces"), "total, extra, pieces",
                       {"total": 1000, "extra": 50, "pieces": 100}),
    "selling_price": (lambda a: num(a, "cost") / (1 - num(a, "margin") / 100), "cost, margin",
                      {"cost": 80, "margin": 20}),
    "stock_value": (lambda a: sum(num({"v": q}, "v") * num({"v": p}, "v") for _, q, p in a["items"]),
                    "items: [[name, qty, price]]", {"items": [["a", 5, 10]]}),
    "reorder_point": (lambda a: num(a, "daily_sale") * num(a, "delivery_days") + num(a, "safety", 0),
                      "daily_sale, delivery_days, safety", {"daily_sale": 5, "delivery_days": 3}),
    "days_of_stock": (lambda a: num(a, "stock") / num(a, "daily_sale"), "stock, daily_sale",
                      {"stock": 50, "daily_sale": 5}),
    "due_amount": (lambda a: num(a, "total") - sum(nums(a, "paid")), "total, paid",
                   {"total": 1000, "paid": [200, 300]}),
    "sales_target": (lambda a: {"per_day": (num(a, "target") - num(a, "sold", 0)) / num(a, "days_left")},
                     "target, sold, days_left", {"target": 30000, "sold": 12000, "days_left": 18}),
    "price_change": (lambda a: "%.2f%%" % ((num(a, "new") - num(a, "old")) / num(a, "old") * 100), "old, new",
                     {"old": 100, "new": 115}),
    "wholesale_retail": (lambda a: {"profit_per_piece": num(a, "retail") - num(a, "wholesale"),
                                    "total": (num(a, "retail") - num(a, "wholesale")) * num(a, "pieces")},
                         "wholesale, retail, pieces", {"wholesale": 40, "retail": 50, "pieces": 100}),
    "rent_per_day": (lambda a: (num(a, "rent") + num(a, "bills", 0)) / num(a, "days", 30), "rent, bills, days",
                     {"rent": 9000}),
    "best_seller": (lambda a: max(dict(a["sold"]).items(), key=lambda kv: num({"v": kv[1]}, "v"))[0],
                    "sold: {name: count}", {"sold": {"tea": 30, "cake": 12}}),
}

pack(globals(), "pack_shop", "Shop and business",
     "shop|invoice|stock|sale|price|profit|দোকান|বিক্রি|মাল|দাম|লাভ|বাকি", TOOLS)
