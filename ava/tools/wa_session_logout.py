"""Tool: Log out WhatsApp: remove the linked device and session, keep saved numbers."""
from .. import waops

NAME = "wa_session_logout"
DESCRIPTION = 'Log out WhatsApp: remove the linked device and session, keep saved numbers. args: {}'


def check(args):
    return "danger", "deletes WhatsApp data; confirm the exact target"


def summarize(args):
    return "wa_session_logout (this phone's WhatsApp setup)"


def run(args, cwd=None):
    return waops.logout()


try:
    from .. import fast2
    fast2.WORDS[NAME] = "whatsapp|number|নাম্বার|নম্বর|হোয়াটস|মুছ|বন্ধ|লগআউট"
except (ImportError, AttributeError):
    pass
