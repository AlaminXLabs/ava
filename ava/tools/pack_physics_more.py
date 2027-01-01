"""25 electricity, wave, light and heat formulas."""
from math import asin, degrees, exp, log, log10, pi, radians, sin, sqrt

from ..formulas import formulas

formulas(globals(), "pack_physics_more", "Electric, wave, light and heat formulas",
         "capacitor|frequency|lens|sound|heat|তড়িৎ|তরঙ্গ|আলো|লেন্স|তাপ", {
    "power_from_resistance": lambda volt=12, ohm=6: volt ** 2 / ohm,
    "current_from_power": lambda watt=100, volt=220: watt / volt,
    "electric_charge": lambda amp=2, seconds=60: amp * seconds,
    "capacitor_energy": lambda farad=0.001, volt=12: farad * volt ** 2 / 2,
    "capacitor_time": lambda ohm=1000, farad=0.001: ohm * farad,
    "series_capacitance": lambda first=10, second=10: first * second / (first + second),
    "resonant_frequency": lambda henry=0.001, farad=0.000001: 1 / (2 * pi * sqrt(henry * farad)),
    "transformer_output": lambda input_volt=220, input_turns=1000, output_turns=55: input_volt * output_turns / input_turns,
    "voltage_divider": lambda volt=12, top_ohm=1000, bottom_ohm=1000: volt * bottom_ohm / (top_ohm + bottom_ohm),
    "wire_resistance": lambda resistivity=1.68e-8, length=100, area_mm2=2.5: resistivity * length / (area_mm2 * 1e-6),
    "coulomb_force": lambda charge1=1e-6, charge2=1e-6, distance=0.1: 8.988e9 * charge1 * charge2 / distance ** 2,
    "wavelength": lambda speed=343, frequency=440: speed / frequency,
    "echo_distance": lambda seconds=2, speed=343: speed * seconds / 2,
    "sound_speed_air": lambda celsius=30: 331.3 * sqrt(1 + celsius / 273.15),
    "decibel_gain": lambda power_out=100, power_in=1: 10 * log10(power_out / power_in),
    "lens_image_distance": lambda focal=10, object_distance=30: focal * object_distance / (object_distance - focal),
    "magnification": lambda image_distance=15, object_distance=30: image_distance / object_distance,
    "lens_power": lambda focal_m=0.5: 1 / focal_m,
    "refraction_angle": lambda angle=45, index1=1, index2=1.33: degrees(asin(index1 * sin(radians(angle)) / index2)),
    "linear_expansion": lambda length=10, coefficient=1.2e-5, rise=30: length * coefficient * rise,
    "mixing_temperature": lambda mass1=1, temp1=100, mass2=2, temp2=25: (mass1 * temp1 + mass2 * temp2) / (mass1 + mass2),
    "gas_pressure_new": lambda pressure=1, volume=2, new_volume=1: pressure * volume / new_volume,
    "gas_volume_heated": lambda volume=1, kelvin=300, new_kelvin=330: volume * new_kelvin / kelvin,
    "heat_flow_watt": lambda conductivity=0.8, area=10, difference=15, thickness=0.2: conductivity * area * difference / thickness,
    "half_life_left": lambda amount=100, time=10, half_life=5: amount * 0.5 ** (time / half_life),
})
