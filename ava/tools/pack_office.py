"""15 office and daily work tools."""
import datetime as dt

from ..packbase import date, items, num, nums, pack, text, whole


def agenda(a):
    h, m = str(a.get("start", "10:00")).split(":")
    now, out = int(h) * 60 + int(m), []
    for name, minutes in a["topics"]:
        out.append("%02d:%02d %s" % (now // 60 % 24, now % 60, name))
        now += int(num({"v": minutes}, "v"))
    return "\n".join(out + ["%02d:%02d end" % (now // 60 % 24, now % 60)])


def table(a):
    rows = [[str(c) for c in r] for r in a["rows"]]
    head = "| " + " | ".join(rows[0]) + " |\n|" + "---|" * len(rows[0])
    return head + "".join("\n| " + " | ".join(r) + " |" for r in rows[1:])


def priority(a):
    order = sorted(a["tasks"], key=lambda t: (-num({"v": t[1]}, "v"), -num({"v": t[2]}, "v")))
    return ["%d. %s" % (i, t[0]) for i, t in enumerate(order, 1)]


def installments(a):
    start, n = date(a, "start"), whole(a, "months", 1, 120)
    out = []
    for i in range(n):
        y, m = divmod(start.month - 1 + i, 12)
        out.append("%d-%02d-%02d: %g" % (start.year + y, m + 1, min(start.day, 28),
                                         round(num(a, "amount") / n, 2)))
    return "\n".join(out)


TOOLS = {
    "meeting_agenda": (agenda, "start, topics: [[name, minutes]]", {"topics": [["plan", 15], ["work", 30]]}),
    "meeting_cost": (lambda a: sum(nums(a, "monthly_salaries")) / 208 * num(a, "hours"), "monthly_salaries, hours",
                     {"monthly_salaries": [20800, 41600], "hours": 2}),
    "markdown_table": (table, "rows (first is heading)", {"rows": [["a", "b"], [1, 2]]}),
    "priority_order": (priority, "tasks: [[name, important 1-5, urgent 1-5]]", {"tasks": [["x", 2, 1], ["y", 5, 3]]}),
    "installment_dates": (installments, "amount, months, start", {"amount": 6000, "months": 3, "start": "2026-01-10"}),
    "leave_balance": (lambda a: num(a, "allowed") - num(a, "taken"), "allowed, taken", {"allowed": 20, "taken": 7}),
    "attendance_percent": (lambda a: "%.1f%%" % (num(a, "present") / num(a, "total") * 100), "present, total",
                           {"present": 22, "total": 26}),
    "salary_cut": (lambda a: num(a, "salary") / num(a, "days", 30) * num(a, "absent"), "salary, days, absent",
                   {"salary": 15000, "absent": 2}),
    "part_salary": (lambda a: num(a, "salary") / num(a, "month_days", 30) * num(a, "worked"),
                    "salary, month_days, worked", {"salary": 15000, "worked": 12}),
    "progress": (lambda a: (lambda p: "[%s%s] %d%%" % ("#" * int(p / 5), "-" * (20 - int(p / 5)), p))(
        max(0, min(100, num(a, "done") / num(a, "total") * 100))), "done, total", {"done": 30, "total": 150}),
    "finish_date": (lambda a: str(dt.date.today() + dt.timedelta(days=int(-(-num(a, "left") // num(a, "per_day"))))),
                    "left, per_day", {"left": 120, "per_day": 10}),
    "serial_numbers": (lambda a: ["%s%0*d" % (a.get("prefix", ""), whole(a, "width", 1, 12, 4), i)
                                  for i in range(whole(a, "start", 0, default=1),
                                                 whole(a, "start", 0, default=1) + whole(a, "count", 1, 100))],
                       "prefix, start, count, width", {"prefix": "INV-", "count": 3}),
    "letter_draft": (lambda a: "তারিখ: %s\nবরাবর,\n%s\n\nবিষয়: %s\n\nজনাব,\n%s\n\nবিনীত,\n%s" % (
        dt.date.today(), text(a, "to"), text(a, "subject"), text(a, "body"), text(a, "from")),
        "to, subject, body, from", {"to": "প্রধান শিক্ষক", "subject": "ছুটি", "body": "ছুটি চাই।", "from": "ক"}),
    "checklist": (lambda a: ["[ ] " + i for i in items(a)], "items", {"items": ["a", "b"]}),
    "age_in_days": (lambda a: (dt.date.today() - date(a, "born")).days, "born (YYYY-MM-DD)", {"born": "2000-01-01"}),
}

pack(globals(), "pack_office", "Office and daily work",
     "meeting|agenda|leave|salary|task|letter|অফিস|মিটিং|ছুটি|হাজিরা|চিঠি|কাজের তালিকা", TOOLS)
