"""15 random choice tools (uses the secure random source)."""
import datetime as dt
import secrets
import string

from ..packbase import date, items, pack, whole

rnd = secrets.SystemRandom()
WORDS = ("river sun mango boat rain field tiger lamp stone cloud bird leaf road star moon tree "
         "fish rose hill wind book door salt honey").split()


def mixed(a):
    values = items(a)
    rnd.shuffle(values)
    return values


def teams(a):
    values, n = mixed(a), whole(a, "teams", 2, 50)
    return {"team %d" % (i + 1): values[i::n] for i in range(n)}


def gift_pairs(a):
    values = mixed(a)
    if len(values) < 3:
        raise ValueError("need 3 or more names")
    return ["%s -> %s" % (x, values[(i + 1) % len(values)]) for i, x in enumerate(values)]


L = {"items": ["a", "b", "c", "d"]}
TOOLS = {
    "random_number": (lambda a: rnd.randint(whole(a, "low", 0, 10 ** 12, 1), whole(a, "high", 0, 10 ** 12, 100)),
                      "low, high", {}),
    "dice": (lambda a: [rnd.randint(1, whole(a, "sides", 2, 1000, 6)) for _ in range(whole(a, "count", 1, 100, 1))],
             "count, sides", {"count": 2}),
    "coin": (lambda a: rnd.choice(["heads", "tails"]), "", {}),
    "pick_one": (lambda a: rnd.choice(items(a)), "items", L),
    "pick_many": (lambda a: rnd.sample(items(a), whole(a, "count", 1, len(items(a)))), "items, count",
                  dict(L, count=2)),
    "shuffle": (mixed, "items", L),
    "make_teams": (teams, "items, teams", dict(L, teams=2)),
    "turn_order": (lambda a: ["%d. %s" % (i, v) for i, v in enumerate(mixed(a), 1)], "items", L),
    "gift_pairs": (gift_pairs, "items", L),
    "yes_or_no": (lambda a: rnd.choice(["yes", "no"]), "", {}),
    "make_password": (lambda a: "".join(rnd.choice(string.ascii_letters + string.digits + "!@#%*-_")
                                        for _ in range(whole(a, "length", 8, 128, 16))), "length", {}),
    "make_passphrase": (lambda a: "-".join(rnd.choice(WORDS) for _ in range(whole(a, "words", 3, 12, 5))),
                        "words", {}),
    "make_pin": (lambda a: "".join(rnd.choice(string.digits) for _ in range(whole(a, "length", 4, 12, 6))),
                 "length", {}),
    "random_colour": (lambda a: "#%06x" % rnd.randrange(1 << 24), "", {}),
    "random_date": (lambda a: (date(a, "from") + dt.timedelta(rnd.randint(
        0, (date(a, "to") - date(a, "from")).days))).isoformat(), "from, to",
        {"from": "2026-01-01", "to": "2026-12-31"}),
}
pack(globals(), "pack_random", "Random choice tools",
     r"random|dice|coin|lottery|pick|team|password|pin|লটারি|বাছাই|পাসওয়ার্ড|দল", TOOLS)
