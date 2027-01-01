"""How fast each AI model answers, and a switch that puts the fastest one first."""
import time

from .cronlib import HOME

LOG = HOME / "speed.log"


def measure(timeout=30):
    """Ask every provider one tiny question. -> [(name, model, seconds or None)]"""
    from . import config
    from .intelligence import router
    from .providers import compat, pool
    rows, data = [], router.load()
    for p in pool.providers(config.load()):
        began = time.time()
        try:
            compat.chat(p["base_url"], p["api_key"], p["model"], [{"role": "user", "content": "Say OK"}], timeout)
            seconds = round(time.time() - began, 1)
        except Exception:
            seconds = None
        info = data["providers"].setdefault(p["name"], {})
        info.update(ok=seconds is not None, checked=time.time(), latency=seconds or 99.0)
        rows.append((p["name"], p["model"], seconds))
    router.save(data)
    return sorted(rows, key=lambda r: r[2] if r[2] is not None else 1e9)


def average():
    try:
        times = [float(line.split("s ", 1)[0]) for line in LOG.read_text().splitlines()[-30:] if "s " in line]
    except (OSError, ValueError):
        return ""
    return "শেষ %d টা উত্তরে গড় সময় %.1f সেকেন্ড।" % (len(times), sum(times) / len(times)) if times else ""


def set_fast(on):
    from .intelligence import router
    data = router.load()
    data["fastest"] = bool(on)
    if on:
        data["on"] = True
    router.save(data)


def report():
    from .intelligence import router
    rows = measure()
    if not rows:
        return "কোনো ক্লাউড মডেল সেট করা নেই।"
    out = ["মডেলগুলোর সময়:"]
    for name, model, seconds in rows:
        out.append("%s (%s): %s" % (name, model, "%.1f সেকেন্ড" % seconds if seconds is not None else "সাড়া নেই"))
    out.append(average())
    out.append("দ্রুততমটা আগে ব্যবহার করতে লিখুন: গতি বাড়াও" if not router.load().get("fastest")
               else "দ্রুত মোড চালু আছে।")
    return "\n".join(x for x in out if x)


def attach(router):
    plain = router.order

    def order(rows, task, data=None, now=None):
        data = data or router.load()
        ranked = plain(rows, task, data, now)
        if not data.get("fastest"):
            return ranked

        def key(p):
            info = data["providers"].get(p.get("_base") or p["name"], {})
            return (info.get("ok") is False, info.get("latency", 9.0))

        return sorted(ranked, key=key)

    router.order = order
