"""15 cricket and football tools."""
import itertools

from ..packbase import items, num, nums, pack, whole


def balls(a, key="overs"):
    value = str(a.get(key))
    done, _, extra = value.partition(".")
    return int(done) * 6 + int(extra or 0)


def table(a):
    rows = sorted(((n, int(w) * 3 + int(d), int(w) + int(d) + int(l)) for n, w, d, l in a["teams"]),
                  key=lambda r: -r[1])
    return ["%d. %s: %d points from %d" % (i, n, p, m) for i, (n, p, m) in enumerate(rows, 1)]


TOOLS = {
    "run_rate": (lambda a: num(a, "runs") * 6 / balls(a), "runs, overs (like 12.3)", {"runs": 90, "overs": "12.3"}),
    "required_rate": (lambda a: (num(a, "target") - num(a, "runs")) * 6 / (num(a, "total_overs") * 6 - balls(a)),
                      "target, runs, overs, total_overs", {"target": 160, "runs": 80, "overs": "10", "total_overs": 20}),
    "balls_left": (lambda a: num(a, "total_overs") * 6 - balls(a), "total_overs, overs",
                   {"total_overs": 20, "overs": "14.2"}),
    "projected_score": (lambda a: int(num(a, "runs") / balls(a) * num(a, "total_overs") * 6),
                        "runs, overs, total_overs", {"runs": 60, "overs": "8", "total_overs": 20}),
    "strike_rate": (lambda a: num(a, "runs") / num(a, "balls") * 100, "runs, balls", {"runs": 45, "balls": 30}),
    "batting_average": (lambda a: num(a, "runs") / num(a, "outs"), "runs, outs", {"runs": 450, "outs": 9}),
    "economy_rate": (lambda a: num(a, "runs") * 6 / balls(a), "runs, overs", {"runs": 28, "overs": "4"}),
    "bowling_average": (lambda a: num(a, "runs") / num(a, "wickets"), "runs, wickets", {"runs": 220, "wickets": 11}),
    "net_run_rate": (lambda a: num(a, "for_runs") * 6 / balls(a, "for_overs")
                     - num(a, "against_runs") * 6 / balls(a, "against_overs"),
                     "for_runs, for_overs, against_runs, against_overs",
                     {"for_runs": 320, "for_overs": "40", "against_runs": 290, "against_overs": "40"}),
    "points_table": (table, "teams: [[name, win, draw, loss]]", {"teams": [["A", 2, 1, 0], ["B", 1, 0, 2]]}),
    "match_fixtures": (lambda a: ["%s - %s" % p for p in itertools.combinations(items(a, "teams"), 2)],
                       "teams", {"teams": ["A", "B", "C"]}),
    "knockout_rounds": (lambda a: {"matches": whole(a, "teams", 2, 1000) - 1,
                                   "rounds": (whole(a, "teams", 2, 1000) - 1).bit_length()}, "teams", {"teams": 16}),
    "goal_difference": (lambda a: sum(nums(a, "scored")) - sum(nums(a, "conceded")), "scored, conceded",
                        {"scored": [2, 1], "conceded": [0, 3]}),
    "team_fee_each": (lambda a: (num(a, "ground") + num(a, "other", 0)) / num(a, "players"), "ground, other, players",
                      {"ground": 2200, "players": 22}),
    "running_pace": (lambda a: "%d:%02d per km" % divmod(round(num(a, "minutes") * 60 / num(a, "km")), 60),
                     "minutes, km", {"minutes": 33, "km": 5}),
}

pack(globals(), "pack_sport", "Cricket and football", "cricket|football|run|over|match|ক্রিকেট|ফুটবল|রান|ওভার|খেলা", TOOLS)
