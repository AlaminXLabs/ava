"""Tool: Show the saved WhatsApp session state."""
from .. import waops

NAME = "wa_session_status"
DESCRIPTION = 'Show the saved WhatsApp session state. args: {}'


def check(args):
    return "safe", "reads or stops only"


def summarize(args):
    return "wa_session_status (this phone's WhatsApp setup)"


def run(args, cwd=None):
    return waops.session_status()


try:
    from .. import fast2
    fast2.WORDS[NAME] = "whatsapp|number|নাম্বার|নম্বর|হোয়াটস|মুছ|বন্ধ|লগআউট"
except (ImportError, AttributeError):
    pass
