"""Tool: List every saved WhatsApp number."""
from .. import waops

NAME = "wa_contact_list"
DESCRIPTION = 'List every saved WhatsApp number. args: {}'


def check(args):
    return "safe", "reads or stops only"


def summarize(args):
    return "wa_contact_list (this phone's WhatsApp setup)"


def run(args, cwd=None):
    return waops.contact_list()


try:
    from .. import fast2
    fast2.WORDS[NAME] = "whatsapp|number|নাম্বার|নম্বর|হোয়াটস|মুছ|বন্ধ|লগআউট"
except (ImportError, AttributeError):
    pass
