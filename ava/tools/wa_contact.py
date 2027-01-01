"""Message another person on WhatsApp for the owner."""
import re

from .. import wacontacts

NAME = "wa_contact"
TOOLSET = "messaging"
DESCRIPTION = ('Message or talk with another person on WhatsApp for the owner. args: {"action": '
               '"send|stop|list", "number": "01XXXXXXXXX", "text": "the message", "goal": "what the talk '
               'is about"}. Replies from that number are answered automatically and shown to the owner. '
               "One number per call; use only numbers the owner gave.")


def check(args):
    action = str(args.get("action", "send"))
    if action == "list":
        return "safe", "reads the list"
    if action == "stop":
        return "safe", "stops a talk"
    return "ask", "sends a WhatsApp message to another person"


def summarize(args):
    return "%s +%s: %s" % (args.get("action", "send"), wacontacts.clean_number(args.get("number", "")),
                           str(args.get("text", ""))[:300])


def run(args, cwd=None):
    action = str(args.get("action", "send"))
    if action == "list":
        return wacontacts.listing()
    if action == "stop":
        return wacontacts.stop(args.get("number", ""))
    if action != "send":
        return "ERROR: action must be send, stop or list"
    return wacontacts.start(args.get("number", ""), args.get("text", ""), args.get("goal", ""))


# show this tool in full, and never treat a message with a phone number as small talk
try:
    from .. import fast, fast2
    fast2.WORDS["wa_contact"] = r"\d{10,}|[০-৯]{10,}|whatsapp|নাম্বার|নম্বর|মেসেজ|number|message"
    fast.ACTION = re.compile(fast.ACTION.pattern + r"|\d{10,}|[০-৯]{10,}|নাম্বার|নম্বর|মেসেজ", re.I)
except (ImportError, AttributeError):
    pass


# CONTACT_REMOVE
_check_before_remove, _run_before_remove = check, run


def check(args):
    if str(args.get("action")) == "remove":
        return "ask", "deletes a saved WhatsApp contact"
    return _check_before_remove(args)


def run(args, cwd=None):
    if str(args.get("action")) == "remove":
        return wacontacts.remove(args.get("number", ""))
    return _run_before_remove(args, cwd)


DESCRIPTION += ' action "remove" deletes the contact; "stop" only ends the talk.' 
