"""15 house building estimate tools (feet unless said otherwise). Rough estimates."""
import math

from ..packbase import num, pack


def area(a):
    return num(a, "length") * num(a, "height")


def volume(a):
    return num(a, "length") * num(a, "width") * num(a, "depth")


def concrete(a):
    wet = volume(a) * 1.54
    c, s, k = num(a, "cement", 1), num(a, "sand", 2), num(a, "stone", 4)
    part = wet / (c + s + k)
    return {"cement_bags": part * c / 1.25, "sand_cft": part * s, "stone_cft": part * k}


def mortar(a):
    wet = num(a, "area") * num(a, "thickness_inch", 0.5) / 12 * 1.33
    part = wet / (1 + num(a, "ratio", 4))
    return {"cement_bags": part / 1.25, "sand_cft": part * num(a, "ratio", 4)}


TOOLS = {
    "brick_count": (lambda a: math.ceil(area(a) * (10.5 if num(a, "inch", 5) >= 10 else 5.25)),
                    "length, height, inch (5 or 10)", {"length": 10, "height": 10}),
    "concrete_mix": (concrete, "length, width, depth, cement, sand, stone", {"length": 10, "width": 10, "depth": 0.5}),
    "plaster_need": (mortar, "area, thickness_inch, ratio", {"area": 100}),
    "tile_count": (lambda a: math.ceil(num(a, "area") / (num(a, "tile_length") * num(a, "tile_width")) * 1.05),
                   "area, tile_length, tile_width", {"area": 100, "tile_length": 2, "tile_width": 2}),
    "paint_litres": (lambda a: num(a, "area") * num(a, "coats", 2) / num(a, "cover", 120), "area, coats, cover",
                     {"area": 600}),
    "rod_weight": (lambda a: {"kg": num(a, "mm") ** 2 / 162 * num(a, "metres") * num(a, "pieces", 1)},
                   "mm, metres, pieces", {"mm": 10, "metres": 12}),
    "wood_cft": (lambda a: num(a, "length") * num(a, "width_inch") * num(a, "thick_inch") / 144
                 * num(a, "pieces", 1), "length, width_inch, thick_inch, pieces",
                 {"length": 8, "width_inch": 6, "thick_inch": 2}),
    "water_tank_litres": (lambda a: volume(a) * 28.317, "length, width, depth", {"length": 4, "width": 4, "depth": 4}),
    "round_tank_litres": (lambda a: math.pi * (num(a, "diameter") / 2) ** 2 * num(a, "depth") * 28.317,
                          "diameter, depth", {"diameter": 4, "depth": 5}),
    "wall_area": (lambda a: area(a) - num(a, "openings", 0), "length, height, openings",
                  {"length": 20, "height": 10, "openings": 21}),
    "room_area": (lambda a: {"sqft": num(a, "length") * num(a, "width"),
                             "sqm": num(a, "length") * num(a, "width") * 0.092903}, "length, width",
                  {"length": 12, "width": 10}),
    "roof_sheets": (lambda a: math.ceil(num(a, "area") / (num(a, "sheet_length") * num(a, "sheet_width", 2.5)) * 1.1),
                    "area, sheet_length, sheet_width", {"area": 300, "sheet_length": 8}),
    "earth_volume": (lambda a: {"cft": volume(a), "loose_cft": volume(a) * 1.25}, "length, width, depth",
                     {"length": 10, "width": 5, "depth": 3}),
    "stair_steps": (lambda a: {"steps": math.ceil(num(a, "height") * 12 / num(a, "rise_inch", 6.5))},
                    "height, rise_inch", {"height": 10}),
    "labour_cost": (lambda a: num(a, "workers") * num(a, "wage") * num(a, "days"), "workers, wage, days",
                    {"workers": 3, "wage": 700, "days": 10}),
}

pack(globals(), "pack_build", "Building estimates",
     "brick|cement|sand|rod|tile|paint|concrete|ইট|সিমেন্ট|বালু|রড|টাইলস|রং|বাড়ি|ছাদ", TOOLS)
