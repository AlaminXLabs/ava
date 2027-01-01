"""What was sent to people and what they answered."""
from .. import wacontacts

NAME = "wa_updates"
TOOLSET = "messaging"
DESCRIPTION = ('Real update on WhatsApp talks: last message sent and replies received. args: {"number": '
               '"optional"}. Online or read status is not available.')


def check(args):
    return "safe", "reads the talk history"


def summarize(args):
    return str(args.get("number", "all"))


def run(args, cwd=None):
    want = wacontacts.clean_number(args.get("number", ""))
    with wacontacts.book() as data:
        items = [(n, v) for n, v in data.items() if not want or n == want]
    if not items:
        return "কারো সাথে কথা হয়নি।"
    items.sort(key=lambda x: -x[1].get("owner_at", 0))
    out = []
    for number, v in items[:10]:
        history = v.get("history") or []
        sent = next((i for i in range(len(history) - 1, -1, -1) if history[i]["role"] == "assistant"), None)
        replies = [h["content"] for h in history if h["role"] == "user"][-3:]
        out.append("+%s\n  শেষ পাঠানো: %s\n  উনার উত্তর: %s" % (
            number, history[sent]["content"][:120] if sent is not None else "-",
            " | ".join(r[:150] for r in replies) or "এখনো কোনো উত্তর নেই"))
    return "\n".join(out) + "\n(অনলাইনে আছেন কিনা বা পড়েছেন কিনা জানা যায় না।)"
