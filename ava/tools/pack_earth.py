"""25 geography, sky, water and environment numbers."""
from math import cos, pi, radians, sqrt

from ..formulas import formulas

formulas(globals(), "pack_earth", "Geography, sky and environment",
         "earth|planet|rain|water|tree|পৃথিবী|গ্রহ|বৃষ্টি|পানি|গাছ|পরিবেশ", {
    "longitude_time_min": lambda degrees=15: degrees * 4,
    "latitude_km": lambda degrees=1: degrees * 111.32,
    "longitude_km": lambda degrees=1, latitude=23.8: degrees * 111.32 * cos(radians(latitude)),
    "horizon_km": lambda eye_height_m=1.7: 3.57 * sqrt(eye_height_m),
    "lightning_km": lambda seconds=6: seconds * 0.343,
    "map_real_km": lambda map_cm=5, scale=50000: map_cm * scale / 100000,
    "population_density": lambda people=10000, area_km2=4: people / area_km2,
    "population_future": lambda people=1000, growth_percent=1.2, years=10: people * (1 + growth_percent / 100) ** years,
    "rain_water_litres": lambda roof_m2=100, rain_mm=20, keep=0.8: roof_m2 * rain_mm * keep,
    "tank_fill_minutes": lambda litres=1000, litres_per_min=40: litres / litres_per_min,
    "pipe_flow_lpm": lambda diameter_mm=25, speed_ms=1.5: pi * (diameter_mm / 2000) ** 2 * speed_ms * 60000,
    "leak_litres_month": lambda drops_per_min=30: drops_per_min * 60 * 24 * 30 * 0.00005,
    "carbon_from_petrol": lambda litres=10: litres * 2.31,
    "carbon_from_diesel": lambda litres=10: litres * 2.68,
    "carbon_from_power": lambda units=100, kg_per_unit=0.6: units * kg_per_unit,
    "tree_height_m": lambda shadow_tree=12, shadow_stick=1.5, stick=1: stick * shadow_tree / shadow_stick,
    "tree_age_guess": lambda girth_cm=100, growth_cm_year=2.5: girth_cm / growth_cm_year,
    "compost_yield_kg": lambda waste_kg=100, percent=40: waste_kg * percent / 100,
    "light_travel_seconds": lambda km=384400: km / 299792.458,
    "weight_on_moon": lambda kg=60: kg * 0.1654,
    "weight_on_mars": lambda kg=60: kg * 0.3794,
    "planet_orbit_years": lambda distance_au=1.52: distance_au ** 1.5,
    "escape_speed_kms": lambda mass_earths=1, radius_earths=1: 11.186 * sqrt(mass_earths / radius_earths),
    "slope_percent": lambda rise=5, run=50: rise / run * 100,
    "river_flow": lambda width=10, depth=2, speed=0.5: width * depth * speed,
})
