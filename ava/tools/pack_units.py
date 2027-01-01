"""15 more unit converters. Each takes value, from, to."""
from ..packbase import num, pack

TABLES = {
    "speed": {"ms": 1, "kmh": 1 / 3.6, "mph": 0.44704, "knot": 0.514444},
    "volume": {"ml": 1, "litre": 1000, "gallon": 3785.41, "cft": 28316.8, "cbm": 1e6},
    "data": {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3, "tb": 1024 ** 4},
    "bitrate": {"kbps": 1, "mbps": 1000, "gbps": 1e6, "kBps": 8, "MBps": 8000},
    "pressure": {"pa": 1, "kpa": 1000, "bar": 1e5, "psi": 6894.757, "atm": 101325},
    "energy": {"j": 1, "kj": 1000, "cal": 4.184, "kcal": 4184, "kwh": 3.6e6},
    "power": {"w": 1, "kw": 1000, "hp": 745.7},
    "time": {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800},
    "angle_units": {"degree": 1, "radian": 57.29578, "grad": 0.9},
    "force": {"newton": 1, "kgf": 9.80665, "lbf": 4.44822},
    "frequency": {"hz": 1, "khz": 1000, "mhz": 1e6, "ghz": 1e9},
    "torque": {"nm": 1, "kgm": 9.80665, "lbft": 1.35582},
    "nautical": {"m": 1, "km": 1000, "nmi": 1852, "fathom": 1.8288},
    "typography": {"pt": 1, "px": 0.75, "inch": 72, "cm": 28.3465, "mm": 2.83465},
}


def maker(units):
    def convert(a):
        return num(a, "value") * units[str(a["from"])] / units[str(a["to"])]
    return convert


def temperature(a):
    value, source, target = num(a, "value"), str(a["from"]).lower(), str(a["to"]).lower()
    celsius = {"c": value, "f": (value - 32) * 5 / 9, "k": value - 273.15}[source]
    return {"c": celsius, "f": celsius * 9 / 5 + 32, "k": celsius + 273.15}[target]


TOOLS = {}
for _name, _units in TABLES.items():
    _keys = list(_units)
    TOOLS["convert_" + _name] = (maker(_units), "value, from, to: " + "|".join(_keys),
                                 {"value": 10, "from": _keys[0], "to": _keys[1]})
TOOLS["convert_temperature"] = (temperature, "value, from, to: c|f|k", {"value": 100, "from": "c", "to": "f"})

pack(globals(), "pack_units", "Unit converters", "convert|unit|kmh|litre|psi|রূপান্তর|একক|কত হয়|তাপমাত্রা", TOOLS)
