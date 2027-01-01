"""Tool: Log out and delete the whole WhatsApp setup."""
from .. import waops

NAME = "wa_account_disconnect"
DESCRIPTION = 'Log out and delete the whole WhatsApp setup. args: {}'


def check(args):
    return "danger", "deletes WhatsApp data; confirm the exact target"


def summarize(args):
    return "wa_account_disconnect (this phone's WhatsApp setup)"


def run(args, cwd=None):
    return waops.disconnect()


try:
    from .. import fast2
    fast2.WORDS[NAME] = "whatsapp|number|নাম্বার|নম্বর|হোয়াটস|মুছ|বন্ধ|লগআউট"
except (ImportError, AttributeError):
    pass
