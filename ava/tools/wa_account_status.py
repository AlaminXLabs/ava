"""Tool: Show WhatsApp numbers and session state."""
from .. import waops

NAME = "wa_account_status"
DESCRIPTION = 'Show WhatsApp numbers and session state. args: {}'


def check(args):
    return "safe", "reads or stops only"


def summarize(args):
    return "wa_account_status (this phone's WhatsApp setup)"


def run(args, cwd=None):
    return waops.account_status()


try:
    from .. import fast2
    fast2.WORDS[NAME] = "whatsapp|number|নাম্বার|নম্বর|হোয়াটস|মুছ|বন্ধ|লগআউট"
except (ImportError, AttributeError):
    pass
