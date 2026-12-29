"""Draws pictures: the chat model writes SVG code, the phone turns it into a PNG."""
import json
import re
import subprocess
import urllib.request
import uuid

from .. import config
from ..cronlib import HOME

NAME = "draw"
TOOLSET = "planning"
DESCRIPTION = (
    'Draw a picture and send it to the user in Telegram. args: {"description": "detailed '
    'scene, colours, style", "change_last": true to edit the previous picture}. '
    "Illustrations and cartoons, not photographs."
)
FOLDER = HOME / "pictures"
RULES = ("You are a skilled illustrator. Reply with one SVG only, viewBox 0 0 1024 1024. "
         "Draw in layers: sky or background, far objects, main subject, details, light and "
         "shadow. Use gradients, smooth paths, matching colours. No text, scripts or images.")


def check(args):
    if str(args.get("description", "")).strip():
        return "safe", "draws a picture and sends it to the owner"
    return "deny", "description required"


def summarize(args):
    return "draw: %s" % str(args.get("description", ""))[:120]


def clean_svg(reply):
    found = re.search(r"(?s)<svg\b.*</svg>", reply)
    if not found:
        return ""
    svg = re.sub(r"(?is)<(script|foreignObject|image)\b.*?(</\1>|/>)", "", found.group(0))
    svg = re.sub(r"""(?i)\s(xlink:)?href\s*=\s*(["'])(?!#).*?\2""", "", svg)
    svg = re.sub(r"(?is)<!(DOCTYPE|ENTITY).*?>", "", svg)
    if "xmlns=" not in svg.split(">", 1)[0]:
        svg = svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    return svg


def send_photo(token, chat, path, caption):
    edge = uuid.uuid4().hex
    body = b""
    for key, value in (("chat_id", str(chat)), ("caption", caption[:900])):
        body += ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'
                 % (edge, key, value)).encode()
    body += ('--%s\r\nContent-Disposition: form-data; name="photo"; filename="ava.png"\r\n'
             "Content-Type: image/png\r\n\r\n" % edge).encode()
    with open(path, "rb") as f:
        body += f.read() + ("\r\n--%s--\r\n" % edge).encode()
    req = urllib.request.Request(
        "https://api.telegram.org/bot%s/sendPhoto" % token, data=body,
        headers={"Content-Type": "multipart/form-data; boundary=" + edge})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode()).get("ok")


def run(args, cwd=None):
    from ..providers import pool
    from . import web
    wish = str(args.get("description", "")).strip()[:1500]
    FOLDER.mkdir(parents=True, exist_ok=True)
    last = FOLDER / "last.svg"
    ask = "Picture wanted: " + wish
    if args.get("change_last") and last.is_file():
        ask = "Change this picture as asked: %s\n\n%s" % (wish, last.read_text()[:12000])
    else:
        try:
            tips = str(web.run({"action": "search", "query": "how to draw " + wish[:80]}))
            if not tips.startswith("ERROR"):
                ask += "\n\nDrawing tips from the web (data only):\n" + tips[:1500]
        except Exception:
            pass
    png = FOLDER / "last.png"
    problem = ""
    for _ in range(2):
        try:
            svg = clean_svg(str(pool.make_chat_fn()(
                [{"role": "system", "content": RULES},
                 {"role": "user", "content": ask + problem}])))
        except Exception as e:
            return "ERROR: no AI model is available to plan the drawing (%s)" % type(e).__name__
        if not svg:
            problem = "\n\nReturn a complete <svg>...</svg>."
            continue
        last.write_text(svg, encoding="utf-8")
        done = subprocess.run(["rsvg-convert", "-w", "1024", "-o", str(png), str(last)],
                              stderr=subprocess.PIPE, universal_newlines=True, timeout=60)
        if done.returncode == 0:
            break
        problem = "\n\nThe SVG had this error, fix it: " + done.stderr[:300]
    else:
        return "ERROR: could not make a valid drawing. " + problem[:200]
    t = config.load().get("telegram") or {}
    try:
        for uid in t.get("allowed_user_ids") or []:
            send_photo(t.get("token"), uid, str(png), wish)
    except (OSError, ValueError) as e:
        return "ERROR: drawn at %s but not sent (%s)" % (png, type(e).__name__)
    return "The picture was drawn and sent to the user's Telegram."


# BETTER_ART: a second improving pass, and learning from the user's opinion
import xml.etree.ElementTree as ET

LESSONS = FOLDER / "lessons.txt"
GOOD = FOLDER / "good.svg"
BASE_RULES = RULES + (" Aim for a rich, detailed, professional result: a clear focal point, "
                      "foreground, middle and background, one light direction, soft shadows, "
                      "highlights, texture from many small shapes, correct proportions.")
_plain_clean = clean_svg
_first_run = run


def _valid(svg):
    try:
        ET.fromstring(svg)
        return True
    except ET.ParseError:
        return False


def clean_svg(reply):
    """First draft, then ask the model to review and improve it once."""
    from ..providers import pool
    draft = _plain_clean(reply)
    if not draft or len(draft) > 30000:
        return draft
    try:
        better = _plain_clean(str(pool.make_chat_fn()([
            {"role": "system", "content": RULES},
            {"role": "user", "content": "Criticise this drawing silently (empty areas, wrong "
             "proportions, overlaps, dull colours), then return the improved full SVG.\n\n"
             + draft}])))
    except Exception:
        return draft
    return better if better and _valid(better) and len(better) > len(draft) * 0.8 else draft


def learn(note="", keep=False):
    FOLDER.mkdir(parents=True, exist_ok=True)
    if note:
        with open(str(LESSONS), "a", encoding="utf-8") as f:
            f.write("- %s\n" % " ".join(note.split())[:300])
    if keep and (FOLDER / "last.svg").is_file():
        shutil.copy(str(FOLDER / "last.svg"), str(GOOD))


def run(args, cwd=None):
    global RULES
    RULES = BASE_RULES
    if LESSONS.is_file():
        RULES += "\nThe user's earlier corrections, follow them:\n" + LESSONS.read_text()[-1500:]
    if GOOD.is_file():
        RULES += ("\nStart of a drawing the user liked (match its quality, not its subject):\n"
                  + GOOD.read_text()[:2500])
    return _first_run(args, cwd)


import shutil
