import json

from ..cronlib import HOME

NAME = "plan"
TOOLSET = "planning"
DESCRIPTION = (
    "Plan and track a multi-step task and finish it step by step. "
    'args: {"action": "create"|"add"|"done"|"fail"|"show"|"clear"}. '
    'create {goal, steps: ["step 1", "step 2"]} (max 20 steps). '
    "add {step}: append a step, e.g. a new approach after a failure. "
    "done {id, note}: mark a step finished AFTER a tool result proved it. "
    "fail {id, note}: mark a step failed, then add another approach. "
    "show prints the plan. clear removes it."
)
FILE = HOME / "plan.json"
MARK = {"todo": "[ ]", "done": "[x]", "failed": "[!]"}


def _load():
    try:
        d = json.loads(FILE.read_text())
    except Exception:
        return None
    ok = isinstance(d, dict) and isinstance(d.get("steps"), list)
    return d if ok else None


def _save(d):
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2))
    tmp.replace(FILE)


def pending():
    d = _load()
    if not d:
        return []
    return [s for s in d["steps"] if s.get("status") == "todo"]


def _render(d):
    rows = []
    for s in d["steps"]:
        mark = MARK.get(s.get("status"), "[ ]")
        line = "%s %d. %s" % (mark, s["id"], s["text"])
        if s.get("note"):
            line += "  (" + s["note"] + ")"
        rows.append(line)
    return "\n".join(rows)


def status_block():
    d = _load()
    if not d:
        return ""
    return (
        "\n\nCURRENT PLAN - goal: %s\n%s\n"
        "Do the first [ ] step now. When a tool result proves a step "
        "worked, mark it done with the plan tool. If a step fails, mark "
        "it failed and add a new step with another approach. "
        "Do not give the final answer while [ ] steps remain."
    ) % (d.get("goal", ""), _render(d))


def reset_if_finished():
    d = _load()
    if d and not pending():
        try:
            FILE.unlink()
        except OSError:
            pass


ACTIONS = ("create", "add", "done", "fail", "show", "clear")


def check(args):
    if str(args.get("action", "")).strip() in ACTIONS:
        return "safe", "updates the task plan"
    return "deny", "unknown plan action"


def summarize(args):
    a = str(args.get("action", "")).strip()
    x = args.get("goal") or args.get("step") or args.get("id") or ""
    return ("plan %s %s" % (a, x)).strip()[:160]


def _steps(raw):
    if isinstance(raw, str):
        raw = raw.splitlines()
    out = []
    for x in raw or []:
        x = str(x).strip().lstrip("-*0123456789.) ").strip()
        if x:
            out.append(x)
    return out[:20]


def _new(i, text):
    return {"id": i, "text": text, "status": "todo", "note": ""}


def run(args, cwd=None):
    a = str(args.get("action", "")).strip()
    if a == "create":
        steps = _steps(args.get("steps"))
        if not steps:
            return "ERROR: steps list is empty"
        goal = str(args.get("goal", "")).strip()[:200]
        d = {"goal": goal,
             "steps": [_new(i + 1, t) for i, t in enumerate(steps)]}
        _save(d)
        return "plan created:\n" + _render(d)
    d = _load()
    if a == "clear":
        try:
            FILE.unlink()
        except OSError:
            pass
        return "plan cleared"
    if not d:
        return "ERROR: no plan yet. Use create first."
    if a == "show":
        return "goal: %s\n%s" % (d.get("goal", ""), _render(d))
    if a == "add":
        t = str(args.get("step", "")).strip()
        if not t:
            return "ERROR: step text required"
        n = max([s["id"] for s in d["steps"]] + [0]) + 1
        d["steps"].append(_new(n, t))
        _save(d)
        return "step added:\n" + _render(d)
    if a in ("done", "fail"):
        try:
            sid = int(str(args.get("id", "")).strip())
        except ValueError:
            return "ERROR: numeric id required"
        for s in d["steps"]:
            if s["id"] == sid:
                s["status"] = "done" if a == "done" else "failed"
                s["note"] = str(args.get("note", "")).strip()[:150]
                _save(d)
                left = len([x for x in d["steps"] if x["status"] == "todo"])
                head = "%d step(s) left" % left
                if not left:
                    head = "all steps handled - give the final answer"
                return head + "\n" + _render(d)
        return "ERROR: no step with id %d" % sid
    return "ERROR: unknown action"
