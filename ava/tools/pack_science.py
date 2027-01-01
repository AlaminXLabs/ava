"""15 school science formulas."""
import math

from ..packbase import num, pack

G = 9.80665


def two(a, x, y):
    return num(a, x), num(a, y)


def sample(*keys):
    return {k: 10 for k in keys}


FORMULAS = {
    "average_velocity": ("distance, time", lambda a: num(a, "distance") / num(a, "time")),
    "acceleration": ("start, end, time", lambda a: (num(a, "end") - num(a, "start")) / num(a, "time")),
    "newton_force": ("mass, acceleration", lambda a: num(a, "mass") * num(a, "acceleration")),
    "weight_force": ("mass", lambda a: num(a, "mass") * G),
    "work_done": ("force, distance", lambda a: num(a, "force") * num(a, "distance")),
    "mechanical_power": ("work, time", lambda a: num(a, "work") / num(a, "time")),
    "kinetic_energy": ("mass, velocity", lambda a: 0.5 * num(a, "mass") * num(a, "velocity") ** 2),
    "potential_energy": ("mass, height", lambda a: num(a, "mass") * G * num(a, "height")),
    "momentum": ("mass, velocity", lambda a: num(a, "mass") * num(a, "velocity")),
    "density": ("mass, volume", lambda a: num(a, "mass") / num(a, "volume")),
    "pressure_on_area": ("force, area", lambda a: num(a, "force") / num(a, "area")),
    "wave_speed": ("frequency, wavelength", lambda a: num(a, "frequency") * num(a, "wavelength")),
    "free_fall": ("height", lambda a: {"seconds": math.sqrt(2 * num(a, "height") / G),
                                       "speed_ms": math.sqrt(2 * G * num(a, "height"))}),
    "heat_needed": ("mass, specific_heat, rise", lambda a: num(a, "mass") * num(a, "specific_heat") * num(a, "rise")),
    "efficiency": ("output, input", lambda a: "%.2f%%" % (num(a, "output") / num(a, "input") * 100)),
}

TOOLS = {k: (f, keys, sample(*keys.split(", "))) for k, (keys, f) in FORMULAS.items()}

pack(globals(), "pack_science", "Science formulas", "physics|force|energy|velocity|বিজ্ঞান|পদার্থ|বল|শক্তি|বেগ|ঘনত্ব", TOOLS)
