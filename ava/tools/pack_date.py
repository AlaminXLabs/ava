"""15 date and time tools."""
import calendar
import datetime as dt

from ..packbase import date, pack, whole

DAYS = list(calendar.day_name)


def add_months(a):
    d, n = date(a), whole(a, "months", -1200, 1200)
    year, month = divmod(d.year * 12 + d.month - 1 + n, 12)
    return dt.date(year, month + 1, min(d.day, calendar.monthrange(year, month + 1)[1])).isoformat()


def age(a):
    born = date(a, "birth")
    today = date(a, "on") if a.get("on") else dt.date.today()
    if born > today:
        raise ValueError("birth date is in the future")
    months = (today.year - born.year) * 12 + today.month - born.month - (today.day < born.day)
    return "%d years %d months" % (months // 12, months % 12)


def next_weekday(a):
    want = [d.lower() for d in DAYS].index(str(a.get("day", "")).lower())
    start = date(a) if a.get("date") else dt.date.today()
    return (start + dt.timedelta((want - start.weekday() - 1) % 7 + 1)).isoformat()


D = {"date": "2026-12-29"}
TOOLS = {
    "days_between": (lambda a: (date(a, "to") - date(a, "from")).days, "from, to",
                     {"from": "2026-01-01", "to": "2026-01-31"}),
    "add_days": (lambda a: (date(a) + dt.timedelta(whole(a, "days", -100000, 100000))).isoformat(), "date, days",
                 dict(D, days=3)),
    "add_months": (add_months, "date, months", {"date": "2026-01-31", "months": 1}),
    "weekday_of": (lambda a: DAYS[date(a).weekday()], "date", D),
    "age_of": (age, "birth, on", {"birth": "2000-05-10", "on": "2026-05-09"}),
    "leap_year": (lambda a: "yes" if calendar.isleap(whole(a, "year", 1, 9999)) else "no", "year", {"year": 2028}),
    "week_number": (lambda a: date(a).isocalendar()[1], "date", D),
    "day_of_year": (lambda a: date(a).timetuple().tm_yday, "date", D),
    "next_weekday": (next_weekday, "day (english), date", dict(D, day="friday")),
    "days_until": (lambda a: (date(a) - dt.date.today()).days, "date", {"date": "2027-12-31"}),
    "unix_to_time": (lambda a: dt.datetime.fromtimestamp(whole(a, "seconds", 0, 4 * 10 ** 9)).strftime(
        "%Y-%m-%d %H:%M:%S"), "seconds", {"seconds": 0}),
    "time_to_unix": (lambda a: int(dt.datetime.strptime(str(a["time"]), "%Y-%m-%d %H:%M").timestamp()),
                     "time 'YYYY-MM-DD HH:MM'", {"time": "2026-12-29 10:00"}),
    "month_days": (lambda a: calendar.monthrange(whole(a, "year", 1, 9999), whole(a, "month", 1, 12))[1],
                   "year, month", {"year": 2026, "month": 2}),
    "quarter_of": (lambda a: "Q%d" % ((date(a).month + 2) // 3), "date", D),
    "weekends_between": (lambda a: sum((date(a, "from") + dt.timedelta(i)).weekday() in (4, 5) for i in range(
        min(max((date(a, "to") - date(a, "from")).days + 1, 0), 40000))), "from, to (Fri, Sat)",
        {"from": "2026-12-01", "to": "2026-12-07"}),
}
pack(globals(), "pack_date", "Date and time tools",
     r"date|day|age|month|year|তারিখ|দিন|বয়স|মাস|বছর|বার", TOOLS)
