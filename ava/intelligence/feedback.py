"""Your /good and /bad move a model up or down for that kind of question."""
from . import router


def rate(good):
    data = router.load()
    last = data.get("last")
    if not last or last.get("rated"):
        return "রেটিং দেওয়ার মতো নতুন উত্তর নেই।"
    info = data["providers"].setdefault(last["name"], {})
    score = info.setdefault("score", {})
    score[last["task"]] = max(-5, min(5, score.get(last["task"], 0) + (1 if good else -1)))
    last["rated"] = True
    router.save(data)
    return "নোট করলাম: %s (%s) %s" % (last["name"], last["task"], "ভালো" if good else "খারাপ")
