"""15 travel and time tools."""
import datetime as dt
import math

from ..packbase import num, nums, pack, text


def clock(value):
    h, m = str(value).split(":")
    return int(h) * 60 + int(m)


def hm(minutes):
    return "%02d:%02d" % (int(minutes) // 60 % 24, int(minutes) % 60)


def points(a):
    lat1, lon1, lat2, lon2 = (math.radians(num(a, k)) for k in ("lat1", "lon1", "lat2", "lon2"))
    return lat1, lon1, lat2, lon2


def distance(a):
    lat1, lon1, lat2, lon2 = points(a)
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return {"km_straight": 12742 * math.asin(math.sqrt(h))}


def bearing(a):
    lat1, lon1, lat2, lon2 = points(a)
    x = math.sin(lon2 - lon1) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    degree = (math.degrees(math.atan2(x, y)) + 360) % 360
    return {"degree": degree, "side": ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[int((degree + 22.5) // 45) % 8]}


BOX = {"lat1": 23.81, "lon1": 90.41, "lat2": 22.36, "lon2": 91.78}

TOOLS = {
    "fuel_cost": (lambda a: num(a, "km") / num(a, "km_per_litre") * num(a, "price"), "km, km_per_litre, price",
                  {"km": 100, "km_per_litre": 45, "price": 125}),
    "mileage": (lambda a: num(a, "km") / num(a, "litres"), "km, litres", {"km": 180, "litres": 4}),
    "trip_hours": (lambda a: num(a, "km") / num(a, "speed") + num(a, "stops_min", 0) / 60, "km, speed, stops_min",
                   {"km": 250, "speed": 40}),
    "arrival_time": (lambda a: hm(clock(a["start"]) + num(a, "hours") * 60), "start (HH:MM), hours",
                     {"start": "07:30", "hours": 6.5}),
    "leave_by": (lambda a: hm((clock(a["arrive"]) - num(a, "travel_min") - num(a, "buffer_min", 15)) % 1440),
                 "arrive, travel_min, buffer_min", {"arrive": "10:00", "travel_min": 45}),
    "speed_needed": (lambda a: num(a, "km") / num(a, "hours"), "km, hours", {"km": 120, "hours": 3}),
    "city_time": (lambda a: hm((clock(a["time"]) + (num(a, "to_utc") - num(a, "from_utc", 6)) * 60) % 1440),
                  "time, from_utc, to_utc", {"time": "12:00", "to_utc": 3}),
    "map_distance": (distance, "lat1, lon1, lat2, lon2", BOX),
    "direction": (bearing, "lat1, lon1, lat2, lon2", BOX),
    "map_link": (lambda a: "https://www.openstreetmap.org/?mlat=%s&mlon=%s#map=15/%s/%s" % (
        num(a, "lat"), num(a, "lon"), num(a, "lat"), num(a, "lon")), "lat, lon", {"lat": 23.81, "lon": 90.41}),
    "trip_budget": (lambda a: num(a, "days") * (num(a, "hotel", 0) + num(a, "food", 0)) + num(a, "transport", 0),
                    "days, hotel, food, transport", {"days": 3, "hotel": 1500, "food": 600, "transport": 2000}),
    "fare_each": (lambda a: (num(a, "fare") + num(a, "toll", 0)) / num(a, "people"), "fare, toll, people",
                  {"fare": 900, "people": 3}),
    "luggage_over": (lambda a: max(0, sum(nums(a, "bags")) - num(a, "limit", 20)), "bags (kg), limit",
                     {"bags": [12, 11]}),
    "walking_time": (lambda a: {"minutes": num(a, "km") / num(a, "speed", 4.5) * 60}, "km, speed", {"km": 2}),
    "time_until": (lambda a: str(dt.datetime.strptime(text(a, "when"), "%Y-%m-%d %H:%M")
                                 - dt.datetime.now().replace(second=0, microsecond=0)),
                   "when (YYYY-MM-DD HH:MM)", {"when": "2030-01-01 00:00"}),
}

pack(globals(), "pack_travel", "Travel and time",
     "travel|trip|fuel|distance|map|arrive|ভ্রমণ|তেল|দূরত্ব|ভাড়া|রাস্তা|কতক্ষণ", TOOLS)
