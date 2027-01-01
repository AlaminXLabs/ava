"""25 geometry formulas."""
import math
from math import cos, pi, radians, sin, sqrt, tan

from ..formulas import formulas

formulas(globals(), "pack_geometry", "Geometry", "geometry|area|volume|জ্যামিতি|ক্ষেত্রফল|আয়তন|পরিসীমা", {
    "square_area": lambda side=4: side ** 2,
    "square_diagonal": lambda side=4: side * sqrt(2),
    "rectangle_perimeter": lambda length=5, width=3: 2 * (length + width),
    "rectangle_diagonal": lambda length=4, width=3: math.hypot(length, width),
    "parallelogram_area": lambda base=6, height=4: base * height,
    "rhombus_area": lambda first_diagonal=6, second_diagonal=8: first_diagonal * second_diagonal / 2,
    "kite_perimeter": lambda short_side=3, long_side=5: 2 * (short_side + long_side),
    "triangle_area_base": lambda base=6, height=4: base * height / 2,
    "triangle_area_angle": lambda first=5, second=6, angle=30: first * second * sin(radians(angle)) / 2,
    "equilateral_area": lambda side=4: sqrt(3) / 4 * side ** 2,
    "isosceles_height": lambda equal_side=5, base=6: sqrt(equal_side ** 2 - (base / 2) ** 2),
    "circle_from_around": lambda around=31.4: {"radius": around / (2 * pi), "area": around ** 2 / (4 * pi)},
    "ring_area": lambda outer=5, inner=3: pi * (outer ** 2 - inner ** 2),
    "arc_length": lambda radius=7, angle=90: pi * radius * angle / 180,
    "chord_length": lambda radius=7, angle=90: 2 * radius * sin(radians(angle) / 2),
    "cylinder_surface": lambda radius=3, height=5: 2 * pi * radius * (radius + height),
    "cone_surface": lambda radius=3, height=4: pi * radius * (radius + math.hypot(radius, height)),
    "hemisphere_volume": lambda radius=3: 2 / 3 * pi * radius ** 3,
    "pyramid_volume": lambda base_area=9, height=4: base_area * height / 3,
    "frustum_volume": lambda big=5, small=3, height=4: pi * height / 3 * (big ** 2 + big * small + small ** 2),
    "prism_volume": lambda base_area=12, length=10: base_area * length,
    "torus_volume": lambda ring_radius=5, tube_radius=1: 2 * pi ** 2 * ring_radius * tube_radius ** 2,
    "cuboid_diagonal": lambda length=2, width=3, height=6: sqrt(length ** 2 + width ** 2 + height ** 2),
    "polygon_angle": lambda sides=6: (sides - 2) * 180 / sides,
    "height_from_shadow": lambda distance=10, angle=45: distance * tan(radians(angle)),
})
