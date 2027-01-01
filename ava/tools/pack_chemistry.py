"""25 chemistry and number formulas."""
from math import comb, factorial, gcd, log10, perm, sqrt

from ..formulas import formulas


def whole(x, top=1000):
    if x != int(x) or not 0 <= x <= top:
        raise ValueError("give a whole number from 0 to %d" % top)
    return int(x)


formulas(globals(), "pack_chemistry", "Chemistry and number formulas",
         "mole|molar|solution|matrix|রসায়ন|মোল|দ্রবণ|লসাগু|গসাগু", {
    "moles_from_mass": lambda grams=36, molar_mass=18: grams / molar_mass,
    "mass_from_moles": lambda moles=2, molar_mass=18: moles * molar_mass,
    "particle_count": lambda moles=1: moles * 6.02214076e23,
    "gas_volume_stp": lambda moles=2: moles * 22.414,
    "molarity": lambda moles=0.5, litres=2: moles / litres,
    "dilution_volume": lambda start_strength=10, start_volume=100, new_strength=2: start_strength * start_volume / new_strength,
    "percent_solution": lambda solute_g=5, solution_g=100: solute_g / solution_g * 100,
    "ppm_value": lambda solute_mg=5, litres=10: solute_mg / litres,
    "ph_from_h": lambda h_concentration=0.001: -log10(h_concentration),
    "h_from_ph": lambda ph=7: 10 ** -ph,
    "percent_yield": lambda got=8, expected=10: got / expected * 100,
    "percent_error": lambda measured=9.7, true_value=9.81: abs(measured - true_value) / abs(true_value) * 100,
    "discriminant": lambda a=1, b=-3, c=2: b * b - 4 * a * c,
    "geometric_term": lambda first=2, ratio=3, n=4: first * ratio ** (whole(n) - 1),
    "geometric_sum": lambda first=2, ratio=3, n=4: first * n if ratio == 1 else first * (ratio ** whole(n) - 1) / (ratio - 1),
    "sum_squares": lambda n=10: n * (n + 1) * (2 * n + 1) / 6,
    "sum_cubes": lambda n=10: (n * (n + 1) / 2) ** 2,
    "lcm_two": lambda first=12, second=18: abs(whole(first, 10 ** 12) * whole(second, 10 ** 12)) // gcd(int(first), int(second)),
    "n_choose_r": lambda n=5, r=2: comb(whole(n), whole(r)),
    "n_arrange_r": lambda n=5, r=2: perm(whole(n), whole(r)),
    "circular_arrangements": lambda n=5: factorial(whole(n, 500) - 1),
    "determinant_2x2": lambda a=1, b=2, c=3, d=4: a * d - b * c,
    "vector_length": lambda x=1, y=2, z=2: sqrt(x * x + y * y + z * z),
    "dot_product": lambda x1=1, y1=2, x2=3, y2=4: x1 * x2 + y1 * y2,
    "line_from_points": lambda x1=1, y1=2, x2=3, y2=6: {"slope": (y2 - y1) / (x2 - x1), "start": y1 - (y2 - y1) / (x2 - x1) * x1},
})
