"""25 tailoring, home, logistics and craft numbers."""
from math import ceil, pi

from ..formulas import formulas

formulas(globals(), "pack_crafts", "Tailoring, home and packing",
         "cloth|curtain|parcel|candle|কাপড়|সেলাই|পর্দা|দর্জি|পার্সেল|বাক্স", {
    "cloth_metres": lambda pieces=10, inch_each=90: pieces * inch_each * 0.0254,
    "cloth_pieces": lambda metres=20, inch_each=45: int(metres / (inch_each * 0.0254)),
    "curtain_width": lambda window_width=60, fullness=2: window_width * fullness,
    "bedsheet_length": lambda bed_length=78, drop=15: bed_length + 2 * drop,
    "tablecloth_round": lambda table_diameter=48, drop=10: table_diameter + 2 * drop,
    "lace_needed": lambda length=80, width=60, extra_percent=5: 2 * (length + width) * (1 + extra_percent / 100),
    "tailor_price": lambda cloth=400, stitching=250, extras=50: cloth + stitching + extras,
    "wallpaper_rolls": lambda wall_area=300, roll_area=57, waste=10: ceil(wall_area * (1 + waste / 100) / roll_area),
    "carpet_cost": lambda length=12, width=10, per_sqft=45: length * width * per_sqft,
    "shelf_count": lambda wall_height=84, gap=14: int(wall_height // gap),
    "picture_spacing": lambda wall=120, frames=3, frame_width=20: (wall - frames * frame_width) / (frames + 1),
    "bulbs_needed": lambda room_m2=12, lux=150, lumen_each=800: ceil(room_m2 * lux / lumen_each),
    "fan_sweep_inch": lambda room_sqft=120: 48 if room_sqft <= 144 else 56,
    "ac_ton_guess": lambda room_sqft=150: room_sqft / 130,
    "parcel_volume_weight": lambda length_cm=30, width_cm=20, height_cm=15: length_cm * width_cm * height_cm / 5000,
    "chargeable_weight": lambda actual_kg=1.5, volume_kg=1.8: max(actual_kg, volume_kg),
    "boxes_in_carton": lambda carton_l=60, carton_w=40, carton_h=30, box_l=10, box_w=10, box_h=10: (carton_l // box_l) * (carton_w // box_w) * (carton_h // box_h),
    "truck_trips": lambda total_ton=45, truck_ton=10: ceil(total_ton / truck_ton),
    "cost_per_parcel": lambda trip_cost=3000, parcels=60: trip_cost / parcels,
    "load_percent": lambda load_kg=750, capacity_kg=1000: load_kg / capacity_kg * 100,
    "candle_wax_g": lambda diameter_cm=6, height_cm=8: pi * (diameter_cm / 2) ** 2 * height_cm * 0.9,
    "soap_batches": lambda bars_wanted=100, bars_per_batch=12: ceil(bars_wanted / bars_per_batch),
    "craft_price": lambda material=120, hours=3, hourly=80, profit_percent=20: (material + hours * hourly) * (1 + profit_percent / 100),
    "knit_stitches": lambda width_cm=40, stitches_per_10cm=22: round(width_cm * stitches_per_10cm / 10),
    "ribbon_for_box": lambda length=20, width=15, height=10, bow=30: 2 * length + 2 * width + 4 * height + bow,
})
