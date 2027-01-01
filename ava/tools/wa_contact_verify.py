"""Tool: Check where one number is saved."""
from .. import waops

NAME = "wa_contact_verify"
DESCRIPTION = 'Check where one number is saved. args: {"number": "8801XXXXXXXXX"}'


def check(args):
    return "safe", "reads or stops only"


def summarize(args):
    return "wa_contact_verify +" + waops.phone(args.get("number", ""))


def run(args, cwd=None):
    n = args.get("number", "")
    return waops.verify(n)


try:
    from .. import fast2
    fast2.WORDS[NAME] = "whatsapp|number|নাম্বার|নম্বর|হোয়াটস|মুছ|বন্ধ|লগআউট"
except (ImportError, AttributeError):
    pass
