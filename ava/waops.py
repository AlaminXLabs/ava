"""WhatsApp management. Six different things that must not be mixed up:
stop a talk, remove a contact, disconnect the integration, log out the session,
remove the linked device, delete the saved numbers. Every change is read back."""
import json
import shutil
import time

from . import config, waadmin

DIR = waadmin.DIR
phone = waadmin.phone


def where(number):
    """Every place this exact number is saved in."""
    wa = config.load().get("whatsapp") or {}
    found = []
    if number == wa.get("owner"):
        found.append("AVA-র নিজের নাম্বার")
    elif number in wa.get("allowed", []):
        found.append("নির্দেশ দেওয়ার অনুমতি")
    if number in waadmin.read("contacts.json"):
        found.append("যোগাযোগের তালিকা")
    if any(number in (str(v) for v in pair) for pair in waadmin.read("lids.json") or []):
        found.append("লুকানো আইডি তালিকা")
    return found


def contact_list():
    return waadmin.listing()


def verify(value):
    number = phone(value)
    if not number:
        return "ERROR: পুরো নাম্বার দিন, যেমন 8801XXXXXXXXX"
    found = where(number)
    return "+%s আছে: %s" % (number, ", ".join(found)) if found else "+%s কোথাও সেভ নেই।" % number


def stop(value):
    from . import wacontacts
    result = wacontacts.stop(value)
    if result.startswith("ERROR"):
        return result
    return result + "\nশুধু কথা বন্ধ হয়েছে। নাম্বার মোছা হয়নি। মুছতে wa_contact_remove লাগবে।"


def remove(value):
    number = phone(value)
    if not number:
        return "ERROR: পুরো নাম্বার দিন, যেমন 8801XXXXXXXXX"
    if number == (config.load().get("whatsapp") or {}).get("owner"):
        return ("ERROR: +%s AVA-র নিজের WhatsApp। কিছু মোছা হয়নি। এটা বাদ দিতে "
                "wa_account_disconnect লাগবে।" % number)
    if not where(number):
        return "ERROR: +%s কোথাও সেভ নেই। কিছু মোছা হয়নি।" % number
    waadmin.remove(number)
    left = where(number)
    if left:
        return "ERROR: মোছা সম্পূর্ণ হয়নি, এখনও আছে: %s" % ", ".join(left)
    return "+%s মোছা হয়েছে এবং যাচাই করা হয়েছে। অন্য নাম্বারে হাত দেওয়া হয়নি।" % number


def has_session():
    return (DIR / "session" / "creds.json").exists()


def session_status():
    creds = waadmin.read("session/creds.json")
    linked = bool(creds and (creds.get("registered") or creds.get("account")))
    lines = ["সেশন ফাইল: %s" % ("আছে" if has_session() else "নেই"),
             "যুক্ত হিসেবে সেভ: %s" % ("হ্যাঁ" if linked else "না")]
    status = waadmin.read("status.json")
    if status:
        lines.append("শেষ অবস্থা: %s (%s)" % (status.get("state", "?"), status.get("at", "?")))
    lines.append("এই মুহূর্তে সার্ভারে যুক্ত কিনা তা এখান থেকে নিশ্চিত করা যায় না; ping পাঠিয়ে দেখুন।")
    return "\n".join(lines)


def account_status():
    return waadmin.listing() + "\n" + session_status()


def logout(wait=25):
    """Ask the running bridge to remove the linked device, then delete the local session."""
    if not has_session():
        return "কোনো সেশন নেই, লগআউট করার কিছু নেই।"
    done = DIR / "logout_done"
    ask = DIR / "logout_request"
    if done.exists():
        done.unlink()
    ask.write_text("1")
    end = time.time() + wait
    while time.time() < end and not done.exists():
        time.sleep(1)
    removed = done.exists() and done.read_text().strip() == "ok"
    for path in (ask, done):
        if path.exists():
            path.unlink()
    shutil.rmtree(str(DIR / "session"), ignore_errors=True)
    if has_session():
        return "ERROR: সেশন ফাইল মোছা যায়নি।"
    if removed:
        return "লগআউট হয়েছে: ফোনের linked device সরানো হয়েছে আর সেশন ফাইল মুছেছি।"
    return ("এখানকার সেশন ফাইল মুছেছি। কিন্তু linked device সরানো নিশ্চিত হয়নি (bridge চালু ছিল না বা "
            "উত্তর দেয়নি)। WhatsApp > Linked devices থেকে নিজে সরান।")


def disconnect():
    first = logout()
    waadmin.disconnect()
    if config.load().get("whatsapp"):
        return "ERROR: সেটিং মোছা যায়নি।"
    return first + "\nসেভ করা নাম্বার আর যোগাযোগের তালিকাও মোছা হয়েছে।"
