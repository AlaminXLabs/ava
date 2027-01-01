"""Date and time, calendar, timers, and sending results to the owner's chats.

    python -m ava.reminders                                   show the time, jobs and calendar
    python -m ava.reminders daily 05:00 "task" [numbers...]   do a task every day and send it
    python -m ava.reminders timer 10 "text"                   remind after 10 minutes
    python -m ava.reminders remove NAME
    python -m ava.reminders test                              send a test message to your chats
"""
import calendar
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta

from . import config, cronlib

CALENDAR = cronlib.HOME / "calendar.json"
DAY_NAMES = ("সোমবার", "মঙ্গলবার", "বুধবার", "বৃহস্পতিবার", "শুক্রবার", "শনিবার", "রবিবার")
DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def now_text():
    n = datetime.now()
    return "%s, %s, সময় %s" % (DAY_NAMES[n.weekday()], n.strftime("%Y-%m-%d"), n.strftime("%H:%M"))


def date_note():
    n = datetime.now().astimezone()
    return ("\n\nRIGHT NOW it is %s (UTC%s). The year is %d. Use this for every date, and put this "
            "year in searches for news. To remind later use the timer tool; for events use the calendar "
            "tool. If asked to do a scheduled job now, list the jobs and do its task."
            % (n.strftime("%A %d %B %Y, %H:%M"), n.strftime("%z"), n.year))


# ------------------------------------------------------------ sending
def deliver(text):
    """Send to the owner on every chat that is set up. -> names of the places."""
    done, cfg = [], config.load()
    text = str(text)[:3500]
    t = cfg.get("telegram") or {}
    if t.get("token") and t.get("allowed_user_ids"):
        try:
            from .providers import telegram as tg
            tg.send_message(t["token"], t["allowed_user_ids"][0], text)
            done.append("Telegram")
        except Exception as e:
            print("telegram send failed: %s" % type(e).__name__)
    w = cfg.get("whatsapp") or {}
    if w.get("owner"):
        from . import wacontacts
        others = [n for n in w.get("allowed") or [] if n != w.get("owner")]
        wacontacts._queue(others[0] if others else w["owner"], text)
        done.append("WhatsApp")
    try:
        from . import nexora
        if nexora.ready():
            n = nexora.load()
            api = nexora.Api(n["server"], n["token"])
            api.call("/messages", {"to": n["owners"][0], "text": text})
            done.append("NEXORA")
    except (ImportError, OSError, KeyError):
        pass
    try:
        subprocess.run(["termux-notification", "--title", "AVA", "--content", text[:400]],
                       timeout=15, capture_output=True)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return done


def notify(text):
    places = deliver("মনে করিয়ে দিচ্ছি (%s):\n%s" % (datetime.now().strftime("%H:%M"), text))
    return "sent to %s: %s" % (", ".join(places) or "nowhere", text)


def ask(payload):
    """Do a task with AVA and send the result. 'SEND:n1,n2|task' also sends it to those numbers."""
    numbers = []
    if payload.startswith("SEND:") and "|" in payload:
        head, payload = payload[5:].split("|", 1)
        numbers = head.split(",")[:5]
    task = payload + date_note()
    try:
        p = subprocess.run([sys.executable, "-m", "ava", "ask", task], capture_output=True, text=True,
                           timeout=600, stdin=subprocess.DEVNULL)
        ok, out = p.returncode == 0, "\n".join(
            x for x in (p.stdout or "").splitlines() if not x.startswith("  ")).strip()
        err = (p.stderr or "").strip()
    except subprocess.TimeoutExpired:
        ok, out, err = False, "", "সময় শেষ (10 মিনিট)"
    if not ok or not out:
        deliver("নির্ধারিত কাজটা করা যায়নি: %s\n%s" % (payload[:100], err[-300:]))
        return "ERROR: " + err[-300:]
    body, lines = out[-3000:], []
    if numbers:
        from . import wacontacts
        for number in numbers:
            lines.append("+%s: %s" % (wacontacts.clean_number(number), wacontacts.start(number, body)))
    places = deliver("নির্ধারিত কাজের ফল (%s):\n%s%s" % (
        datetime.now().strftime("%H:%M"), body, "\n\n" + "\n".join(lines) if lines else ""))
    return "sent to %s" % (", ".join(places) or "nowhere")


# ------------------------------------------------------------ timers
def add_timer(text, minutes=None, at=None):
    """-> reply. minutes from now, or at 'HH:MM' / 'YYYY-MM-DD HH:MM'."""
    n = datetime.now()
    if minutes is not None:
        minutes = float(minutes)
        if not 0 < minutes <= 525600:
            return "ERROR: minutes must be 1 to 525600"
        due = n + timedelta(minutes=minutes, seconds=59)
    else:
        at = str(at or "").translate(DIGITS).strip()
        if re.match(r"^\d{1,2}:\d\d$", at):
            h, m = (int(x) for x in at.split(":"))
            due = n.replace(hour=h, minute=m, second=0, microsecond=0)
            due += timedelta(days=1 if due <= n else 0)
        else:
            due = datetime.strptime(at, cronlib.FMT)
    stamp = due.strftime(cronlib.FMT)
    name = "timer-%d" % int(time.time() * 1000 % 100000000)
    cronlib.add_job(name, "once " + stamp, "notify", str(text or "টাইমার শেষ")[:500])
    return "টাইমার সেট: %s-এ জানাব (নাম %s)। AVA (ava-run) চালু থাকতে হবে।" % (stamp, name)


def jobs_text():
    rows = ["%s: %s | পরের বার %s%s | %s" % (j["name"], j["spec"], j["next"],
            "" if j["enabled"] else " (বন্ধ)", j["payload"][:80]) for j in cronlib.list_jobs()]
    return "\n".join(rows) or "কোনো টাইমার বা নির্ধারিত কাজ নেই।"


def daily(at, task, numbers=()):
    from . import wacontacts
    clean = [wacontacts.clean_number(x) for x in numbers]
    if not all(clean):
        return "ERROR: a phone number is not complete"
    payload = ("SEND:%s|%s" % (",".join(clean[:5]), task)) if clean else task
    name = "daily-" + at.replace(":", "")
    cronlib.remove_job(name)
    _, first = cronlib.add_job(name, "daily " + at, "ask", payload)
    return "প্রতিদিন %s-এ করা হবে (প্রথমবার %s), নাম %s।" % (at, first, name)


# ------------------------------------------------------------ calendar
def events():
    try:
        rows = json.loads(CALENDAR.read_text())
        return rows if isinstance(rows, list) else []
    except (OSError, ValueError):
        return []


def _store(rows):
    CALENDAR.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(CALENDAR) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sorted(rows, key=lambda e: (e["date"], e.get("time", ""))), f, ensure_ascii=False)
    os.replace(tmp, str(CALENDAR))


def add_event(date, title, at=""):
    date, at = str(date).translate(DIGITS).strip(), str(at or "").translate(DIGITS).strip()
    datetime.strptime(date, "%Y-%m-%d")
    if at:
        at = datetime.strptime(at, "%H:%M").strftime("%H:%M")
    if not str(title).strip():
        return "ERROR: title required"
    ident = str(int(time.time() * 1000) % 1000000)
    _store(events() + [{"id": ident, "date": date, "time": at, "title": str(title)[:300]}])
    extra = ""
    if at and datetime.strptime(date + " " + at, cronlib.FMT) > datetime.now():
        cronlib.add_job("event-" + ident, "once %s %s" % (date, at), "notify", str(title)[:300])
        extra = " সেই সময়ে মনে করিয়ে দেব।"
    return "ক্যালেন্ডারে রাখলাম: %s %s %s (আইডি %s)।%s" % (date, at, title, ident, extra)


def remove_event(ident):
    rows = events()
    keep = [e for e in rows if e["id"] != str(ident)]
    if len(keep) == len(rows):
        return "ERROR: no event with that id"
    _store(keep)
    cronlib.remove_job("event-%s" % ident)
    return "মুছলাম।"


def event_text(prefix=""):
    today = datetime.now().strftime("%Y-%m-%d")
    rows = ["%s %s %s (আইডি %s)" % (e["date"], e.get("time", ""), e["title"], e["id"])
            for e in events() if (e["date"].startswith(prefix) if prefix else e["date"] >= today)]
    return "\n".join(rows[:60]) or "ক্যালেন্ডারে কিছু নেই।"


def month_text(month=""):
    n = datetime.now()
    y, m = (int(x) for x in month.split("-")) if month else (n.year, n.month)
    return "%s\n%s" % (calendar.TextCalendar(6).formatmonth(y, m).rstrip(),
                       event_text("%04d-%02d" % (y, m)))


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    try:
        if not a:
            print("এখন:", now_text())
            print("\nনির্ধারিত কাজ:\n" + jobs_text())
            print("\nক্যালেন্ডার:\n" + event_text())
        elif a[0] == "daily" and len(a) >= 3:
            print(daily(a[1], a[2], a[3:]))
        elif a[0] == "timer" and len(a) == 3:
            print(add_timer(a[2], minutes=a[1]))
        elif a[0] == "remove" and len(a) == 2:
            print("মুছলাম:", cronlib.remove_job(a[1]))
        elif a == ["test"]:
            print("পাঠালাম:", ", ".join(deliver("AVA পরীক্ষা: " + now_text())) or "কোনো চ্যাট সেট করা নেই")
        else:
            print(__doc__)
            return 1
    except ValueError as e:
        print("ভুল:", e)
        return 1
    return 0


# SAID_LOG
_deliver_before_log = deliver


def deliver(text):
    from . import continuity
    continuity.note(text)
    return _deliver_before_log(text)


if __name__ == "__main__":
    sys.exit(main())
