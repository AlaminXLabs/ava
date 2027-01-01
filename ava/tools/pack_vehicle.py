"""15 vehicle tools."""
import datetime as dt

from ..packbase import date, num, nums, pack


def later(a, key, default):
    return str(date(a, key) + dt.timedelta(days=int(num(a, "days", default))))


TOOLS = {
    "cost_per_km": (lambda a: num(a, "money") / num(a, "km"), "money, km", {"money": 500, "km": 200}),
    "range_km": (lambda a: num(a, "litres") * num(a, "km_per_litre"), "litres, km_per_litre",
                 {"litres": 8, "km_per_litre": 45}),
    "litres_needed": (lambda a: num(a, "km") / num(a, "km_per_litre"), "km, km_per_litre",
                      {"km": 300, "km_per_litre": 40}),
    "litres_for_money": (lambda a: num(a, "money") / num(a, "price"), "money, price", {"money": 500, "price": 125}),
    "oil_change_due": (lambda a: num(a, "last_km") + num(a, "every", 2000) - num(a, "now_km"),
                       "last_km, now_km, every", {"last_km": 10000, "now_km": 11200}),
    "service_date": (lambda a: later(a, "last", 90), "last (YYYY-MM-DD), days", {"last": "2026-01-01"}),
    "paper_expiry_days": (lambda a: (date(a, "expiry") - dt.date.today()).days, "expiry", {"expiry": "2030-01-01"}),
    "tyre_diameter_inch": (lambda a: num(a, "rim") + 2 * num(a, "width") * num(a, "aspect") / 100 / 25.4,
                           "width, aspect, rim", {"width": 100, "aspect": 90, "rim": 17}),
    "kmh_to_ms": (lambda a: num(a, "kmh") / 3.6, "kmh", {"kmh": 72}),
    "stopping_distance_m": (lambda a: num(a, "kmh") / 3.6 * num(a, "react", 1.5) + (num(a, "kmh") / 3.6) ** 2 / 13,
                            "kmh, react (seconds); rough, dry road", {"kmh": 50}),
    "ride_profit": (lambda a: num(a, "income") - num(a, "fuel", 0) - num(a, "rent", 0) - num(a, "other", 0),
                    "income, fuel, rent, other", {"income": 1500, "fuel": 300}),
    "ev_charge_cost": (lambda a: num(a, "volt") * num(a, "ah") / 1000 * 1.2 * num(a, "unit_price"),
                       "volt, ah, unit_price", {"volt": 60, "ah": 100, "unit_price": 9}),
    "km_log_total": (lambda a: sum(nums(a, "km")), "km list", {"km": [12, 30, 8]}),
    "vehicle_value": (lambda a: num(a, "price") * (1 - num(a, "rate", 12) / 100) ** num(a, "years"),
                      "price, years, rate", {"price": 150000, "years": 3}),
    "trip_each": (lambda a: (num(a, "km") / num(a, "km_per_litre") * num(a, "price") + num(a, "toll", 0))
                  / num(a, "people"), "km, km_per_litre, price, toll, people",
                  {"km": 200, "km_per_litre": 15, "price": 125, "people": 4}),
}

pack(globals(), "pack_vehicle", "Vehicles", "bike|car|fuel|mileage|tyre|বাইক|গাড়ি|তেল|অটো|সার্ভিস", TOOLS)
