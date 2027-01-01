"""15 farming, fish and livestock tools. Rates come from you; no medicine doses."""
import datetime as dt
import math

from ..packbase import date, num, pack


def per(a, total_key, area_key="decimal"):
    return num(a, total_key) * num(a, area_key)


TOOLS = {
    "seed_need": (lambda a: per(a, "kg_per_decimal"), "kg_per_decimal, decimal", {"kg_per_decimal": 0.2, "decimal": 33}),
    "fertilizer_need": (lambda a: {k: num({"v": v}, "v") * num(a, "decimal") for k, v in dict(a["rates"]).items()},
                        "rates: {name: kg per decimal}, decimal", {"rates": {"urea": 1.0, "tsp": 0.5}, "decimal": 10}),
    "plant_count": (lambda a: int(num(a, "decimal") * 40.47 / (num(a, "row_m") * num(a, "gap_m"))),
                    "decimal, row_m, gap_m", {"decimal": 10, "row_m": 1, "gap_m": 0.5}),
    "yield_per_decimal": (lambda a: num(a, "total_kg") / num(a, "decimal"), "total_kg, decimal",
                          {"total_kg": 600, "decimal": 33}),
    "crop_profit": (lambda a: {"income": num(a, "kg") * num(a, "price"),
                               "profit": num(a, "kg") * num(a, "price") - num(a, "cost")}, "kg, price, cost",
                    {"kg": 800, "price": 30, "cost": 15000}),
    "harvest_date": (lambda a: str(date(a, "sown") + dt.timedelta(days=int(num(a, "days")))), "sown, days",
                     {"sown": "2026-01-01", "days": 140}),
    "feed_days": (lambda a: num(a, "stock_kg") / (num(a, "animals") * num(a, "kg_each")),
                  "stock_kg, animals, kg_each", {"stock_kg": 500, "animals": 100, "kg_each": 0.1}),
    "feed_ratio": (lambda a: num(a, "feed_kg") / num(a, "gain_kg"), "feed_kg, gain_kg", {"feed_kg": 320, "gain_kg": 200}),
    "egg_rate": (lambda a: "%.1f%%" % (num(a, "eggs") / num(a, "hens") * 100), "eggs, hens", {"eggs": 82, "hens": 100}),
    "milk_income": (lambda a: num(a, "litres_day") * num(a, "price") * num(a, "days", 30),
                    "litres_day, price, days", {"litres_day": 12, "price": 70}),
    "pond_fish_count": (lambda a: int(num(a, "decimal") * num(a, "fish_per_decimal")), "decimal, fish_per_decimal",
                        {"decimal": 30, "fish_per_decimal": 40}),
    "fish_feed_day": (lambda a: num(a, "fish") * num(a, "gram_each") * num(a, "percent", 3) / 100000,
                      "fish, gram_each, percent", {"fish": 1000, "gram_each": 100}),
    "cow_weight_estimate": (lambda a: {"kg_about": num(a, "girth_inch") ** 2 * num(a, "length_inch") / 300 * 0.4536},
                            "girth_inch, length_inch", {"girth_inch": 70, "length_inch": 60}),
    "irrigation_litres": (lambda a: num(a, "decimal") * 40.47 * num(a, "depth_cm") * 10, "decimal, depth_cm",
                          {"decimal": 10, "depth_cm": 5}),
    "sacks_needed": (lambda a: math.ceil(num(a, "kg") / num(a, "sack_kg", 50)), "kg, sack_kg", {"kg": 820}),
}

pack(globals(), "pack_farm", "Farm, fish and animals",
     "seed|crop|fertil|fish|cow|egg|milk|farm|কৃষি|ধান|সার|বীজ|মাছ|গরু|মুরগি|ডিম|দুধ", TOOLS)
