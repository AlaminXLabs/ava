"""BotFather / GroupFather chats (owner only)."""
from . import appchat as A

FATHERS = ("botfather", "groupfather")
HELP = {
    "botfather": "/newbot নাম\n/newuser নাম (আলাদা কী)\n/api বটের_নাম\n/remove নাম\n/list",
    "groupfather": "/newgroup নাম [সদস্য...]\n/newchannel নাম [সদস্য...]\n"
                   "/join গ্রুপ নাম\n/remove নাম\n/list",
}
CMDS = {"botfather": {"/newbot": "add bot", "/newuser": "add user",
                      "/remove": "remove", "/list": "list"},
        "groupfather": {"/newgroup": "group", "/newchannel": "channel", "/join": "join",
                        "/remove": "remove", "/list": "list"}}


def api(name):
    name = name.lower()
    with A.db(save=True) as d:
        bot = d["users"].get(name)
        if not bot or bot["type"] != "bot":
            return "এই নামে কোনো বট নেই।"
        bot.setdefault("key", A.secrets.token_urlsafe(18))
        bot["external"] = True
    url = A.public_url() or "http://127.0.0.1:8788"
    return ("বট: %s\nURL: %s\nAPI key: %s\n\nHeader: Authorization: Bearer KEY\n"
            "GET /chats\nGET /messages?chat=ID&after=0\n"
            'POST /send {"chat":"ID","text":"..."}\n\nএই বট এখন বাইরের এজেন্ট চালাবে।'
            % (name, url, bot["key"]))


def answer(father, text):
    parts = text.split()
    cmd = parts[0].lower() if parts else ""
    if cmd == "/api" and father == "botfather" and len(parts) == 2:
        return api(parts[1])
    if cmd in CMDS[father]:
        return A.admin(" ".join([CMDS[father][cmd]] + parts[1:]))
    return HELP[father]


def handle(ch, uid, chat, text):
    """True if this message was for a father chat or was /start in a group."""
    if uid != "owner":
        return False
    for f in FATHERS:
        if chat == A.dm(uid, f):
            reply = answer(f, text)
            with A.db(save=True) as d:
                A.add_message(d, chat, f, reply)
            return True
    if text.strip().lower() == "/start" and chat.startswith("g:"):
        with A.db(save=True) as d:
            g = d["groups"].get(chat[2:])
            if g and "ava" not in g["members"]:
                g["members"].append("ava")
        ch.send(chat, "আমি চালু আছি। @ava লিখে কাজ বলুন।")
        return True
    return False
