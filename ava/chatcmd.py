"""Owner commands typed in any chat. Handled here, without the AI model."""
import os
import re
import shlex
import subprocess
import sys
import threading

HELP = ("মেসেজে যা লিখবেন:\n"
        "ghadd নাম টোকেন কাজ  - GitHub অ্যাকাউন্ট যোগ\n"
        "ghlist  - অ্যাকাউন্টের তালিকা\n"
        "ghrole নাম কাজ  - কোন কাজের জন্য\n"
        "ghremove নাম  - সরানো\n"
        "ghpush নাম রিপো  - AVA-র সোর্স কোড private রিপোতে\n"
        "ghlearn নাম রিপো  - শেখা ডাটা দিনে একবার গিটহাবে\n"
        "মডেল ইনস্টল 7  - লোকাল মডেল\n"
        "আপডেট ইনস্টল করো\n"
        "ভার্সন / কি শিখলে / টুল দেখাও\n"
        "তোমার নাম রিয়া, আমার নাম করিম  - নাম বদলানো\n"
        "restart  - AVA রিস্টার্ট\n"
        "cmd smart scan|status|test|on|off  - ক্লাউড মডেল\n"
        "cmd smallmodels  /  cmd smallmodels delete  - লোকাল মডেল\n"
        "cmd reminders  /  cmd reminders daily 05:00 \"কাজ\"  /  cmd reminders timer 10 \"কথা\"\n"
        "cmd nexora status|allow ID|deny ID\n"
        "cmd wadelivery  - WhatsApp পাঠানোর ফল\n"
        "cmd backup  - লোকাল মডেল পরীক্ষা")

GH = re.compile(r"^\s*/?(ghlist|ghhelp|ghrole|ghremove|ghpush|ghlearn)(?:\s+(.*?))?\s*$", re.I | re.S)
MODEL = re.compile(r"^\s*(?:(?:লোকাল\s+)?মডেল\s+ইনস্টল|install\s+model)\s+([0-9০-৯]{1,2})\s*(?:করো|কর)?\s*[।.!]?\s*$", re.I)
RUN = re.compile(r"^\s*/?cmd\s+([a-z]+)(?:\s+(.*?))?\s*$", re.I | re.S)
# what may be run from a chat: module -> first words allowed ("" means no argument)
ALLOWED = {
    "smart": ("", "scan", "test", "status", "tier", "use", "models", "on", "off"),
    "smallmodels": ("", "delete", "on", "off"),
    "reminders": ("", "daily", "timer", "remove", "test"),
    "lessons": ("", "show", "clear", "backup", "restore", "auto"),
    "nexora": ("status", "allow", "deny"),
    "nexoraserver": ("", "off"),
    "wadelivery": ("",),
    "backup": ("",),
    "updates": ("",),
}
BUSY = threading.Lock()


def tell(text):
    from . import reminders
    reminders.deliver(text)


def install_model(number):
    if not BUSY.acquire(False):
        return "আরেকটা মডেল ইনস্টল চলছে, শেষ হলে আবার বলুন।"

    def work():
        try:
            top = os.path.expanduser("~/ava")
            done = subprocess.run([sys.executable, "-m", "ava.smallmodels", "install", str(number)],
                                  cwd=top, env=dict(os.environ, PYTHONPATH=top), stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=3600)
            tail = done.stdout.decode("utf-8", "replace").strip()[-600:]
            tell(("লোকাল মডেল %d ইনস্টল হয়ে চালু হয়েছে।" if done.returncode == 0 else
                  "লোকাল মডেল %d ইনস্টল হয়নি।") % number + "\n" + tail)
        except Exception as error:
            tell("লোকাল মডেল %d ইনস্টল হয়নি: %s" % (number, str(error)[:200]))
        finally:
            BUSY.release()

    threading.Thread(target=work, daemon=False).start()
    return "মডেল %d ডাউনলোড শুরু হলো। শেষ হলে ফল জানাব। এর মধ্যে AVA বন্ধ করবেন না।" % number


def run_command(module, rest):
    try:
        args = shlex.split(rest)
    except ValueError:
        return "উদ্ধৃতি চিহ্ন ঠিক নেই।"
    if module not in ALLOWED or (args[0] if args else "") not in ALLOWED[module]:
        return "এটা মেসেজ থেকে চালানো যায় না। ghhelp লিখে তালিকা দেখুন।"
    top = os.path.expanduser("~/ava")
    try:
        done = subprocess.run([sys.executable, "-m", "ava." + module] + args, cwd=top,
                              env=dict(os.environ, PYTHONPATH=top, NO_COLOR="1"), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
    except subprocess.TimeoutExpired:
        return "১০ মিনিটেও শেষ হয়নি, থামিয়ে দিলাম।"
    out = done.stdout.decode("utf-8", "replace").strip()[-3000:]
    return out or ("হয়েছে।" if done.returncode == 0 else "হয়নি।")


def restart():
    try:
        from . import updates
    except ImportError:
        return "রিস্টার্টের জন্য আগে অটো আপডেট ইনস্টল করতে হবে।"
    updates.restart_later()
    return "কয়েক সেকেন্ড পরে AVA রিস্টার্ট হবে।"


def handle(text):
    """-> the reply, or None when the message is not one of these commands."""
    if text.strip().lower().lstrip("/") in ("restart", "রিস্টার্ট", "রিস্টার্ট করো"):
        return restart()
    found = RUN.match(text)
    if found:
        return run_command(found.group(1).lower(), found.group(2) or "")
    found = MODEL.match(text)
    if found:
        number = int(found.group(1).translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")))
        from . import smallmodels
        if not 1 <= number <= len(smallmodels.MODELS):
            return "১ থেকে %d এর মধ্যে নম্বর দিন।" % len(smallmodels.MODELS)
        return install_model(number)
    found = GH.match(text)
    if not found:
        return None
    from . import accounts, lessons
    word, args = found.group(1).lower(), (found.group(2) or "").split()
    try:
        if word == "ghhelp":
            return HELP
        if word == "ghlist":
            return accounts.listing()
        if word == "ghremove" and len(args) == 1:
            accounts.get(args[0])
            data = accounts.load()
            del data[args[0]]
            accounts.save(data)
            return "'%s' সরানো হয়েছে।" % args[0]
        if word == "ghrole" and len(args) >= 2:
            accounts.get(args[0])
            data = accounts.load()
            data[args[0]]["role"] = " ".join(args[1:])
            accounts.save(data)
            return "ঠিক আছে, '%s' অ্যাকাউন্টের কাজ লিখে রাখলাম।" % args[0]
        if word == "ghpush" and len(args) == 2:
            return accounts.push_source(args[0], args[1])
        if word == "ghlearn" and len(args) == 2:
            answer = lessons.backup(args[0], args[1])
            data = lessons.load()
            data["auto"] = args
            lessons.save(data)
            return answer + "\nএখন থেকে দিনে একবার নিজে রাখব।"
    except Exception as error:
        return "হয়নি: %s" % str(error)[:300]
    return HELP
