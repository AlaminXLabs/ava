"""15 event and group money tools."""
import datetime as dt
import math

from ..packbase import date, items, num, nums, pack, whole


def money(a, key):
    return {str(k): num({"v": v}, "v") for k, v in dict(a[key]).items()}


def pending(a):
    paid, each = money(a, "paid"), num(a, "each")
    return {k: each - v for k, v in paid.items() if v < each} or "সবাই দিয়েছে"


TOOLS = {
    "guest_budget": (lambda a: num(a, "guests") * num(a, "per_guest") + num(a, "other", 0), "guests, per_guest, other",
                     {"guests": 150, "per_guest": 350}),
    "budget_per_guest": (lambda a: (num(a, "budget") - num(a, "fixed", 0)) / num(a, "guests"), "budget, fixed, guests",
                         {"budget": 60000, "guests": 150}),
    "tables_needed": (lambda a: math.ceil(num(a, "guests") / num(a, "seats", 8)), "guests, seats", {"guests": 150}),
    "serving_rounds": (lambda a: math.ceil(num(a, "guests") / num(a, "seats")), "guests, seats",
                       {"guests": 300, "seats": 80}),
    "fund_total": (lambda a: {"total": sum(money(a, "paid").values()), "people": len(money(a, "paid"))},
                   "paid: {name: taka}", {"paid": {"a": 500, "b": 300}}),
    "fund_due": (pending, "each, paid: {name: taka}", {"each": 500, "paid": {"a": 500, "b": 300}}),
    "fund_balance": (lambda a: sum(money(a, "paid").values()) - sum(money(a, "spent").values()),
                     "paid: {name: taka}, spent: {item: taka}", {"paid": {"a": 500}, "spent": {"food": 300}}),
    "tour_each": (lambda a: (num(a, "transport") + num(a, "food", 0) + num(a, "stay", 0)) / num(a, "people"),
                  "transport, food, stay, people", {"transport": 8000, "people": 10}),
    "qurbani_share": (lambda a: {"each": (num(a, "price") + num(a, "cost", 0)) / whole(a, "shares", 1, 7, 7)},
                      "price, cost, shares (1-7)", {"price": 140000, "shares": 7}),
    "meat_share": (lambda a: {"each_of_three": num(a, "kg") / 3}, "kg", {"kg": 90}),
    "meal_rate": (lambda a: num(a, "bazar") / sum(money(a, "meals").values()), "bazar, meals: {name: count}",
                  {"bazar": 9000, "meals": {"a": 60, "b": 40}}),
    "meal_bill": (lambda a: (lambda rate: {k: round(v * rate - money(a, "paid").get(k, 0), 2)
                                           for k, v in money(a, "meals").items()})(
        num(a, "bazar") / sum(money(a, "meals").values())), "bazar, meals, paid; minus means to get back",
        {"bazar": 9000, "meals": {"a": 60, "b": 40}, "paid": {"a": 5000}}),
    "duty_roster": (lambda a: {str(date(a, "start") + dt.timedelta(days=i)): items(a, "people")[
        i % len(items(a, "people"))] for i in range(whole(a, "days", 1, 62))}, "start, days, people",
        {"start": "2026-01-01", "days": 4, "people": ["a", "b"]}),
    "days_before_event": (lambda a: {"reminders": [str(date(a, "event") - dt.timedelta(days=d))
                                                   for d in (30, 7, 1)]}, "event (YYYY-MM-DD)", {"event": "2026-05-01"}),
    "donation_total": (lambda a: sum(nums(a, "amounts")), "amounts", {"amounts": [100, 500]}),
}

pack(globals(), "pack_event", "Events, mess and group money",
     "event|guest|fund|meal|mess|qurbani|অনুষ্ঠান|বিয়ে|চাঁদা|মেস|মিল|কোরবানি|মেহমান", TOOLS)
