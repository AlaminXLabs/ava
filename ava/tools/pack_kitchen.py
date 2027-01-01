"""15 cooking and food shopping tools."""
import math

from ..packbase import num, pack


def mul(a, key, factor):
    return num(a, key) * factor


def per_person(a, grams):
    return {"kg": num(a, "people") * num(a, "gram_each", grams) / 1000}


TOOLS = {
    "cup_to_ml": (lambda a: mul(a, "cups", 240), "cups", {"cups": 2}),
    "ml_to_cup": (lambda a: num(a, "ml") / 240, "ml", {"ml": 500}),
    "spoon_to_ml": (lambda a: {"ml": num(a, "tbsp", 0) * 15 + num(a, "tsp", 0) * 5}, "tbsp, tsp", {"tbsp": 2}),
    "flour_cup_gram": (lambda a: mul(a, "cups", 125), "cups", {"cups": 2}),
    "sugar_cup_gram": (lambda a: mul(a, "cups", 200), "cups", {"cups": 1}),
    "oven_celsius": (lambda a: (num(a, "f") - 32) * 5 / 9, "f (Fahrenheit)", {"f": 350}),
    "rice_for_people": (lambda a: per_person(a, 100), "people, gram_each", {"people": 20}),
    "meat_for_people": (lambda a: per_person(a, 180), "people, gram_each", {"people": 20}),
    "dal_for_people": (lambda a: per_person(a, 30), "people, gram_each", {"people": 20}),
    "water_for_rice": (lambda a: {"cups": num(a, "rice_cups") * num(a, "ratio", 2)}, "rice_cups, ratio",
                       {"rice_cups": 3}),
    "recipe_cost": (lambda a: sum(num({"v": v}, "v") for v in dict(a["costs"]).values()) / num(a, "serves", 1),
                    "costs: {item: taka}, serves", {"costs": {"rice": 100, "oil": 40}, "serves": 4}),
    "month_grocery": (lambda a: {k: num({"v": v}, "v") * num(a, "days", 30) for k, v in dict(a["daily"]).items()},
                      "daily: {item: amount}, days", {"daily": {"rice_kg": 1.5}}),
    "gas_cylinder_days": (lambda a: num(a, "kg", 12) * 1000 / num(a, "gram_per_day"), "kg, gram_per_day",
                          {"gram_per_day": 400}),
    "packet_compare": (lambda a: "first" if num(a, "price1") / num(a, "size1") <= num(a, "price2") / num(a, "size2")
                       else "second", "price1, size1, price2, size2",
                       {"price1": 50, "size1": 500, "price2": 90, "size2": 1000}),
    "cooking_batches": (lambda a: math.ceil(num(a, "people") / num(a, "per_batch")), "people, per_batch",
                        {"people": 55, "per_batch": 20}),
}

pack(globals(), "pack_kitchen", "Cooking and food", "cook|recipe|cup|rice|রান্না|চাল|মাংস|ডাল|বাজার|গ্যাস", TOOLS)
