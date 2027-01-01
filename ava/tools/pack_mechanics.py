"""25 mechanics formulas (SI units)."""
from math import cos, pi, radians, sin, sqrt

from ..formulas import formulas

G = 9.80665

formulas(globals(), "pack_mechanics", "Mechanics", "motion|projectile|torque|gravity|গতি|ত্বরণ|ঘর্ষণ|মহাকর্ষ", {
    "final_velocity": lambda start=5, acceleration=2, time=3: start + acceleration * time,
    "distance_accel": lambda start=5, acceleration=2, time=3: start * time + acceleration * time ** 2 / 2,
    "velocity_from_distance": lambda start=0, acceleration=2, distance=25: sqrt(start ** 2 + 2 * acceleration * distance),
    "braking_distance": lambda speed=20, deceleration=5: speed ** 2 / (2 * deceleration),
    "projectile_range": lambda speed=20, angle=45: speed ** 2 * sin(radians(2 * angle)) / G,
    "projectile_height": lambda speed=20, angle=45: (speed * sin(radians(angle))) ** 2 / (2 * G),
    "projectile_time": lambda speed=20, angle=45: 2 * speed * sin(radians(angle)) / G,
    "friction_force": lambda coefficient=0.4, normal_force=100: coefficient * normal_force,
    "incline_force": lambda mass=10, angle=30: mass * G * sin(radians(angle)),
    "centripetal_force": lambda mass=2, speed=5, radius=4: mass * speed ** 2 / radius,
    "angular_speed": lambda rpm=60: 2 * pi * rpm / 60,
    "torque_value": lambda force=50, arm=0.4, angle=90: force * arm * sin(radians(angle)),
    "lever_force": lambda load=100, load_arm=0.5, effort_arm=2: load * load_arm / effort_arm,
    "pulley_effort": lambda load=200, ropes=4: load / ropes,
    "gear_speed": lambda drive_teeth=40, driven_teeth=20, drive_rpm=100: drive_rpm * drive_teeth / driven_teeth,
    "belt_speed": lambda diameter=0.3, rpm=300: pi * diameter * rpm / 60,
    "spring_force": lambda stiffness=200, stretch=0.1: stiffness * stretch,
    "spring_energy": lambda stiffness=200, stretch=0.1: stiffness * stretch ** 2 / 2,
    "pendulum_period": lambda length=1: 2 * pi * sqrt(length / G),
    "impulse_force": lambda mass=1, velocity_change=10, time=0.5: mass * velocity_change / time,
    "collision_velocity": lambda mass1=2, speed1=5, mass2=3, speed2=0: (mass1 * speed1 + mass2 * speed2) / (mass1 + mass2),
    "water_pressure_depth": lambda depth=10: 1000 * G * depth,
    "buoyant_force": lambda volume=0.01, fluid_density=1000: fluid_density * volume * G,
    "gravity_force": lambda mass1=1000, mass2=1000, distance=10: 6.674e-11 * mass1 * mass2 / distance ** 2,
    "pump_power_watt": lambda litres_per_min=100, lift_m=10, efficiency=0.6: litres_per_min / 60 * G * lift_m / efficiency,
})
