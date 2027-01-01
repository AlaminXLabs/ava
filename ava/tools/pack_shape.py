"""15 shape and geometry tools."""
import math

from ..packbase import num, pack


def p(a, *keys):
    values = [num(a, k) for k in keys]
    if any(v < 0 for v in values):
        raise ValueError("lengths cannot be negative")
    return values


def polygon(a):
    pts = [(num({"v": x}, "v"), num({"v": y}, "v")) for x, y in a["points"]]
    if len(pts) < 3:
        raise ValueError("need 3 or more points")
    return abs(sum(x * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * y
                   for i, (x, y) in enumerate(pts))) / 2


def heron(a):
    x, y, z = p(a, "a", "b", "c")
    s = (x + y + z) / 2
    if s <= max(x, y, z):
        raise ValueError("these sides do not make a triangle")
    return math.sqrt(s * (s - x) * (s - y) * (s - z))


def cylinder(a):
    r, h = p(a, "radius", "height")
    return math.pi * r * r * h


def cone(a):
    return cylinder(a) / 3


def sphere(a):
    r, = p(a, "radius")
    return {"volume": 4 / 3 * math.pi * r ** 3, "surface": 4 * math.pi * r * r}


def cube(a):
    s, = p(a, "side")
    return {"volume": s ** 3, "surface": 6 * s * s}


def box(a):
    x, y, z = p(a, "length", "width", "height")
    return {"volume": x * y * z, "surface": 2 * (x * y + y * z + z * x)}


XY = "x1, y1, x2, y2"
PAIR = {"x1": 0, "y1": 0, "x2": 3, "y2": 4}
TOOLS = {
    "cylinder_volume": (cylinder, "radius, height", {"radius": 1, "height": 2}),
    "cone_volume": (cone, "radius, height", {"radius": 1, "height": 3}),
    "sphere": (sphere, "radius", {"radius": 1}),
    "cube": (cube, "side", {"side": 2}),
    "box": (box, "length, width, height", {"length": 2, "width": 3, "height": 4}),
    "trapezoid_area": (lambda a: (p(a, "a")[0] + p(a, "b")[0]) / 2 * p(a, "height")[0], "a, b, height",
                       {"a": 2, "b": 4, "height": 3}),
    "ellipse_area": (lambda a: math.pi * p(a, "a")[0] * p(a, "b")[0], "a, b (half axes)", {"a": 2, "b": 1}),
    "polygon_area": (polygon, "points [[x,y],...]", {"points": [[0, 0], [4, 0], [4, 3]]}),
    "distance": (lambda a: math.hypot(num(a, "x2") - num(a, "x1"), num(a, "y2") - num(a, "y1")), XY, PAIR),
    "midpoint": (lambda a: [(num(a, "x1") + num(a, "x2")) / 2, (num(a, "y1") + num(a, "y2")) / 2], XY, PAIR),
    "slope": (lambda a: (num(a, "y2") - num(a, "y1")) / (num(a, "x2") - num(a, "x1")), XY, PAIR),
    "triangle_sides_area": (heron, "a, b, c", {"a": 3, "b": 4, "c": 5}),
    "sector_area": (lambda a: math.pi * p(a, "radius")[0] ** 2 * p(a, "degrees")[0] / 360, "radius, degrees",
                    {"radius": 2, "degrees": 90}),
    "regular_polygon_area": (lambda a: p(a, "sides")[0] * p(a, "length")[0] ** 2 / (
        4 * math.tan(math.pi / num(a, "sides"))), "sides, length", {"sides": 4, "length": 3}),
    "angle_convert": (lambda a: {"radians": math.radians(num(a, "degrees")), "gradians": num(a, "degrees") / 0.9},
                      "degrees", {"degrees": 180}),
}
pack(globals(), "pack_shape", "Geometry tools",
     r"area|volume|triangle|circle|ক্ষেত্রফল|আয়তন|ত্রিভুজ|বৃত্ত", TOOLS)
