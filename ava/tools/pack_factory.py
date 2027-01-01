"""25 production, stock and staff numbers."""
from math import ceil, sqrt

from ..formulas import formulas

formulas(globals(), "pack_factory", "Production, stock and staff", "production|factory|order|worker|উৎপাদন|কারখানা|কর্মী|মজুদ", {
    "economic_order_qty": lambda yearly_demand=1200, order_cost=500, holding_cost=12: sqrt(2 * yearly_demand * order_cost / holding_cost),
    "orders_per_year": lambda yearly_demand=1200, order_size=200: yearly_demand / order_size,
    "safety_stock": lambda max_daily=20, max_days=7, average_daily=12, average_days=5: max_daily * max_days - average_daily * average_days,
    "takt_time": lambda available_min=480, demand=240: available_min / demand,
    "cycle_time": lambda work_min=480, units=200: work_min / units,
    "output_per_hour": lambda units=400, hours=8: units / hours,
    "machines_needed": lambda demand=900, per_machine=200: ceil(demand / per_machine),
    "utilization": lambda used_hours=6, available_hours=8: used_hours / available_hours * 100,
    "defect_rate": lambda defects=6, checked=300: defects / checked * 100,
    "first_pass_yield": lambda good=285, started=300: good / started * 100,
    "equipment_effectiveness": lambda availability=90, performance=95, quality=99: availability * performance * quality / 10000,
    "downtime_percent": lambda down_min=30, planned_min=480: down_min / planned_min * 100,
    "material_needed": lambda units=100, per_unit=1.2, waste_percent=5: units * per_unit * (1 + waste_percent / 100),
    "scrap_cost": lambda scrap_units=10, unit_cost=45: scrap_units * unit_cost,
    "unit_total_cost": lambda material=30, labour=15, overhead=10: material + labour + overhead,
    "piece_wage": lambda pieces=120, rate=8, bonus=100: pieces * rate + bonus,
    "labour_productivity": lambda output=1000, labour_hours=80: output / labour_hours,
    "staff_needed": lambda work_hours=300, hours_each=8, days=10: ceil(work_hours / (hours_each * days)),
    "work_days_needed": lambda work=1000, workers=5, per_worker_day=20: ceil(work / (workers * per_worker_day)),
    "days_with_more_workers": lambda days=12, workers=10, new_workers=15: days * workers / new_workers,
    "together_time": lambda first_hours=6, second_hours=3: first_hours * second_hours / (first_hours + second_hours),
    "turnover_rate": lambda left=3, average_staff=40: left / average_staff * 100,
    "absent_rate": lambda absent_days=20, staff=25, work_days=26: absent_days / (staff * work_days) * 100,
    "overtime_cost": lambda hours=10, hourly=80, times=2: hours * hourly * times,
    "batch_count": lambda total=1000, batch_size=64: ceil(total / batch_size),
})
