"""Lets AVA look at a picture."""
import base64
import json
import os
import urllib.request
from pathlib import Path

from ava import config, envkeys
from ava.providers import compat, pool

NAME = "see"
TOOLSET = "media"
DESCRIPTION = (
    'Look at a picture and say what is in it, including any writing. '
    'args: {"path": "<picture file path, or last for the newest received one>", '
    '"question": "<optional>"}'
)
FOLDERS = ("ava-received", "ava-images")


def _picture(path):
    if path in ("", "last"):
        rows = sorted((Path.home() / "ava-received").glob("*.*"), key=lambda p: p.stat().st_mtime)
        if not rows:
            raise ValueError("no picture has been received yet")
        return rows[-1]
    return Path(path).expanduser().resolve()


def check(args):
    path = str(args.get("path", "")).strip()
    if path in ("", "last"):
        return "safe", "looks at the newest received picture"
    home = Path.home().resolve()
    full = Path(path).expanduser().resolve()
    if any((home / f) in full.parents for f in FOLDERS):
        return "safe", "looks at a picture"
    return "ask", "sends a picture from your phone to the AI service"


def _mime(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise ValueError("not a picture file")


def _choices():
    """Each saved AI service; OpenRouter's free router picks a model that can see."""
    plist = [p for p in pool.providers(config.load()) if p.get("enabled", True)]
    plist.sort(key=lambda p: 0 if "generativelanguage" in p["base_url"] else
               1 if "openrouter" in p["base_url"] else 2)
    out = []
    for p in plist:
        if p.get("name") == "local":
            continue
        out.append((p, p["model"]))
        if "openrouter" in p["base_url"] and p["model"] != "openrouter/free":
            out.append((p, "openrouter/free"))
    return out


def _cloudflare(data, question):
    account, token = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_KEY")
    if not (account and token):
        raise ValueError("Cloudflare keys not saved")
    req = urllib.request.Request(
        "https://api.cloudflare.com/client/v4/accounts/%s/ai/run/@cf/llava-hf/llava-1.5-7b-hf" % account,
        data=json.dumps({"image": list(data), "prompt": question, "max_tokens": 512}).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json",
                 "User-Agent": "ava"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode())["result"]["description"]


def run(args, cwd=None):
    envkeys.load_env()
    try:
        path = _picture(str(args.get("path", "")).strip())
        if path.stat().st_size > 4 * 1024 * 1024:
            return "ERROR: picture is larger than 4 MB"
        data = path.read_bytes()
        kind = _mime(data)
    except (OSError, ValueError) as e:
        return "ERROR: %s" % e
    question = str(args.get("question", "")).strip() or (
        "Describe this picture in Bengali: the things in it and any writing you can read.")
    ask = question + "\nIf you received no picture, answer only NOIMAGE."
    messages = [{"role": "user", "content": [
        {"type": "text", "text": ask},
        {"type": "image_url", "image_url": {
            "url": "data:%s;base64,%s" % (kind, base64.b64encode(data).decode())}}]}]
    errors = []
    for p, model in _choices():
        try:
            answer = compat.chat(p["base_url"], p["api_key"], model, messages).strip()
            if answer and "NOIMAGE" not in answer:
                return answer[:3000]
            errors.append("%s: cannot see pictures" % p["name"])
        except compat.ApiError as e:
            errors.append("%s: %s" % (p["name"], str(e).replace(p["api_key"], "***")[:80]))
    try:
        return str(_cloudflare(data, question))[:3000]
    except (OSError, ValueError, KeyError, TypeError) as e:
        errors.append("cloudflare: %s" % str(e)[:80])
    return "ERROR: no service could look at the picture. " + "; ".join(errors)
