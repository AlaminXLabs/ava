"""See, remove and add WhatsApp numbers.

Run:  cd ~/ava && python -m ava.waadmin
"""
import json
import shutil
import sys

from . import config
from .cronlib import HOME

DIR = HOME / "whatsapp"
BN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def phone(value):
    digits = "".join(str(int(c)) for c in str(value).translate(BN) if c.isdigit())
    if len(digits) == 11 and digits.startswith("01"):
        digits = "88" + digits
    return digits if 10 <= len(digits) <= 15 else ""


def read(name):
    try:
        data = json.loads((DIR / name).read_text())
        return data if isinstance(data, (dict, list)) else {}
    except (OSError, ValueError):
        return {}


def restart():
    DIR.mkdir(parents=True, exist_ok=True)
    (DIR / "restart_later").write_text("1")


def listing():
    wa = config.load().get("whatsapp") or {}
    lines = ["AVA-র নাম্বার: %s" % (wa.get("owner") or "নেই")]
    lines += ["নির্দেশ দিতে পারে: %s" % n for n in wa.get("allowed", []) if n != wa.get("owner")]
    lines += ["যোগাযোগের তালিকায়: %s" % n for n in read("contacts.json")]
    return "\n".join(lines)


def disconnect():
    shutil.rmtree(str(DIR / "session"), ignore_errors=True)
    for name in ("contacts.json", "lids.json", "told", "last_hello", "last_pair"):
        if (DIR / name).exists():
            (DIR / name).unlink()
    cfg = config.load()
    cfg.pop("whatsapp", None)
    config.save(cfg)
    restart()
    return "WhatsApp পুরো বাদ দিলাম। ফোনের WhatsApp > Linked devices থেকেও ডিভাইসটা সরান।"


def remove(number):
    number = phone(number)
    if not number:
        return "পুরো নাম্বার দিন, যেমন 8801XXXXXXXXX।"
    cfg = config.load()
    wa = cfg.get("whatsapp") or {}
    if number == wa.get("owner"):
        return disconnect()
    done = []
    if number in wa.get("allowed", []):
        wa["allowed"] = [n for n in wa["allowed"] if n != number]
        config.save(cfg)
        done.append("অনুমতির তালিকা")
    from . import wacontacts
    with wacontacts.book() as contacts:
        if contacts.pop(number, None) is not None:
            done.append("যোগাযোগের তালিকা")
    lids = read("lids.json")
    if lids:
        (DIR / "lids.json").write_text(json.dumps([x for x in lids if x[1] != number]))
    if not done:
        return "+%s কোনো তালিকায় নেই।\n%s" % (number, listing())
    restart()
    return "+%s মুছে দিলাম (%s)।" % (number, ", ".join(done))


def add(number):
    """Give a number the right to command AVA; it also gets the connect message."""
    number = phone(number)
    cfg = config.load()
    wa = cfg.get("whatsapp") or {}
    if not number or not wa.get("owner"):
        return "আগে WhatsApp সেটআপ করুন, আর পুরো নাম্বার দিন।"
    rest = [n for n in wa.get("allowed", []) if n not in (wa["owner"], number)]
    wa["allowed"] = [wa["owner"]] + ([number] if number != wa["owner"] else []) + rest
    cfg["whatsapp"] = wa
    config.save(cfg)
    restart()
    return "+%s যোগ করলাম।" % number


def main():
    print(listing())
    print("\n1) Remove a number\n2) Add your own number\n3) Disconnect WhatsApp\n4) Exit")
    choice = input("Choose: ").strip()
    if choice == "1":
        print(remove(input("Number: ")))
    elif choice == "2":
        print(add(input("Number: ")))
    elif choice == "3":
        print(disconnect())


if __name__ == "__main__":
    sys.exit(main())
