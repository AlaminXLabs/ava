"""Send a WhatsApp message to an allowed number (the owner)."""
import json
import time

from ..cronlib import HOME
from .. import config

NAME = "wa_send"
TOOLSET = "messaging"
DESCRIPTION = ('Send a WhatsApp message to the owner. args: {"text": "...", "to": "optional allowed number"}. '
               "Use it to report a finished task or when the owner asks to be messaged on WhatsApp.")


def check(args):
    return "safe", "only the owner's allowed numbers"


def summarize(args):
    return str(args.get("text", ""))[:100]


def run(args, cwd=None):
    cfg = config.load().get("whatsapp") or {}
    allowed, ava = cfg.get("allowed") or [], cfg.get("owner")
    if not allowed:
        return "ERROR: WhatsApp is not set up"
    to = "".join(c for c in str(args.get("to") or "") if c.isdigit())
    to = to or ([n for n in allowed if n != ava] or allowed)[0]
    if to not in allowed:
        return "ERROR: that number is not in the allowed list"
    if not str(args.get("text", "")).strip():
        return "ERROR: empty message"
    box = HOME / "whatsapp" / "outbox"
    box.mkdir(parents=True, exist_ok=True)
    (box / ("%d.json" % time.time_ns())).write_text(json.dumps({"to": to, "text": str(args["text"])[:3000]}))
    return "queued; it is sent while WhatsApp is running"
