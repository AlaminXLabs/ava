"""Tool: Delete one number from AVA's lists. Use when the user says delete or remove a number."""
from .. import waops

NAME = "wa_contact_remove"
DESCRIPTION = 'Delete one number from AVA\'s lists. Use when the user says delete or remove a number. args: {"number": "8801XXXXXXXXX"}'


def check(args):
    return "danger", "deletes WhatsApp data; confirm the exact target"


def summarize(args):
    return "wa_contact_remove +" + waops.phone(args.get("number", ""))


def run(args, cwd=None):
    n = args.get("number", "")
    return waops.remove(n)


try:
    from .. import fast2
    fast2.WORDS[NAME] = "whatsapp|number|নাম্বার|নম্বর|হোয়াটস|মুছ|বন্ধ|লগআউট"
except (ImportError, AttributeError):
    pass
