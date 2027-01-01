"""Model choice.

    python -m ava.smart scan                  which models work now (also finds free backups)
    python -m ava.smart test                  small tests: maths, Bangla, code
    python -m ava.smart status                the order used for each kind of question
    python -m ava.smart models NAME           models a provider offers
    python -m ava.smart use NAME TASK MODEL   TASK: chat code reasoning long  (MODEL off removes)
    python -m ava.smart tier NAME paid|free   correct a wrong guess
    python -m ava.smart on | off
"""
import sys

from . import config
from .intelligence import evaluator, router
from .providers import pool


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else "status"
    rows = {p["name"]: p for p in pool.providers(config.load())}
    data = router.load()
    if cmd == "scan":
        evaluator.scan()
        return 0
    if cmd == "test":
        print("This sends 3 small questions to every model (paid ones use a little credit).")
        evaluator.test()
        return 0
    if cmd == "status":
        print("smart choice:", "on" if data["on"] else "off")
        for task in router.TASKS:
            line = ["%s [%s]" % (p["model"], router.tier_of(p, data["providers"].get(p["name"], {})))
                    for p in router.order(list(rows.values()), task, data)]
            print("%-10s %s" % (task, " -> ".join(line) or "(no providers)"))
        return 0
    if cmd in ("on", "off"):
        data["on"] = cmd == "on"
    elif cmd == "models" and len(a) == 2 and a[1] in rows:
        print("\n".join(evaluator.model_list(rows[a[1]])) or "The provider gave no list.")
        return 0
    elif cmd == "tier" and len(a) == 3 and a[1] in rows and a[2] in ("paid", "free"):
        data["providers"].setdefault(a[1], {})["tier"] = a[2]
    elif cmd == "use" and len(a) == 4 and a[1] in rows and a[2] in router.TASKS:
        models = data["providers"].setdefault(a[1], {}).setdefault("models", {})
        if a[3] == "off":
            models.pop(a[2], None)
        else:
            models[a[2]] = a[3]
    else:
        print(__doc__)
        print("Your providers: " + (", ".join(rows) or "none"))
        return 1
    router.save(data)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
