"""15 electricity and device tools."""
import math

from ..packbase import num, nums, pack


def ohm(a):
    v, i, r = a.get("volt"), a.get("amp"), a.get("ohm")
    if v in (None, ""):
        return {"volt": num(a, "amp") * num(a, "ohm")}
    if i in (None, ""):
        return {"amp": num(a, "volt") / num(a, "ohm")}
    if r in (None, ""):
        return {"ohm": num(a, "volt") / num(a, "amp")}
    raise ValueError("leave one of volt, amp, ohm empty")


def units(a):
    return num(a, "watt") * num(a, "count", 1) * num(a, "hours") * num(a, "days", 30) / 1000


TOOLS = {
    "ohms_law": (ohm, "two of volt, amp, ohm", {"volt": 220, "ohm": 440}),
    "power_watts": (lambda a: num(a, "volt") * num(a, "amp"), "volt, amp", {"volt": 220, "amp": 2}),
    "appliance_units": (units, "watt, count, hours, days", {"watt": 75, "count": 3, "hours": 8}),
    "appliance_cost": (lambda a: units(a) * num(a, "unit_price"), "watt, count, hours, days, unit_price",
                       {"watt": 75, "hours": 8, "unit_price": 8}),
    "battery_backup_hours": (lambda a: num(a, "ah") * num(a, "volt", 12) * 0.8 / num(a, "load_watt"),
                             "ah, volt, load_watt", {"ah": 100, "load_watt": 200}),
    "battery_size_ah": (lambda a: num(a, "load_watt") * num(a, "hours") / (num(a, "volt", 12) * 0.8),
                        "load_watt, hours, volt", {"load_watt": 200, "hours": 3}),
    "solar_panel_watt": (lambda a: num(a, "daily_wh") / (num(a, "sun_hours", 4.5) * 0.75), "daily_wh, sun_hours",
                         {"daily_wh": 1000}),
    "series_resistance": (lambda a: sum(nums(a, "ohms")), "ohms", {"ohms": [10, 20]}),
    "parallel_resistance": (lambda a: 1 / sum(1 / x for x in nums(a, "ohms")), "ohms", {"ohms": [10, 10]}),
    "led_resistor": (lambda a: (num(a, "supply") - num(a, "led_volt", 2)) / (num(a, "milliamp", 15) / 1000),
                     "supply, led_volt, milliamp", {"supply": 5}),
    "phone_charge_hours": (lambda a: num(a, "battery_mah") / (num(a, "charger_ma") * 0.8), "battery_mah, charger_ma",
                           {"battery_mah": 5000, "charger_ma": 2000}),
    "download_time": (lambda a: {"minutes": num(a, "mb") * 8 / num(a, "mbps") / 60}, "mb, mbps",
                      {"mb": 396, "mbps": 5}),
    "storage_count": (lambda a: int(num(a, "free_gb") * 1000 / num(a, "item_mb")), "free_gb, item_mb",
                      {"free_gb": 8, "item_mb": 4}),
    "screen_ppi": (lambda a: math.hypot(num(a, "width"), num(a, "height")) / num(a, "inch"), "width, height, inch",
                   {"width": 1080, "height": 2400, "inch": 6.5}),
    "video_size_mb": (lambda a: num(a, "mbps") * num(a, "minutes") * 60 / 8, "mbps, minutes",
                      {"mbps": 4, "minutes": 10}),
}

pack(globals(), "pack_electric", "Electricity and devices",
     "volt|watt|amp|ohm|battery|solar|charge|download|বিদ্যুৎ|ব্যাটারি|সোলার|চার্জ|ইউনিট", TOOLS)
