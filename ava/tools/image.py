import base64
import json
import os
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

NAME = "image"
TOOLSET = "media"
DESCRIPTION = (
    'Create a real picture file from a text description. '
    'args: {"action": "generate"|"list", "prompt": "<detailed English description>", "width": 1024, "height": 1024, "name": "optional-file-name"}. '
    'YOU write the prompt: turn the user\'s request into a rich English description (subject, style, light, colors, '
    'composition) and pass it here. The tool saves the image and returns its path; never say a picture was made unless the '
    'result shows a saved file. Free service first (Pollinations), then Cloudflare Workers AI or Hugging Face if keys are saved.'
)
OUT = Path.home() / "ava-images"
UA = "AVA-agent/0.1 (https://github.com/AlaminXLabs/ava)"


def _s(args, key):
    return str(args.get(key, "")).strip()


def check(args):
    if _s(args, "action") in ("generate", "list"):
        return "safe", "creates a picture file in your home folder"
    return "deny", "unknown image action"


def summarize(args):
    return "%s %s" % (_s(args, "action"), _s(args, "prompt")[:120])


def _kind(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return ""


def _http(url, data=None, headers=None, timeout=120):
    req = urllib.request.Request(url, data=data, headers=dict({"User-Agent": UA}, **(headers or {})))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(15 * 1024 * 1024), r.headers.get("Content-Type", "")


def _pollinations(prompt, w, h):
    url = "https://image.pollinations.ai/prompt/%s?width=%d&height=%d&nologo=true&seed=%d" % (
        urllib.parse.quote(prompt), w, h, int(time.time()) % 100000)
    return _http(url)[0]


def _cloudflare(prompt, w, h):
    acct, key = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_KEY")
    if not (acct and key):
        raise ValueError("Cloudflare keys not saved")
    url = "https://api.cloudflare.com/client/v4/accounts/%s/ai/run/@cf/black-forest-labs/flux-1-schnell" % acct
    body, ctype = _http(url, json.dumps({"prompt": prompt, "steps": 4}).encode(),
                        {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    if "json" in ctype:
        return base64.b64decode(json.loads(body)["result"]["image"])
    return body


def _huggingface(prompt, w, h):
    tok = os.environ.get("HF_TOKEN")
    if not tok:
        raise ValueError("HF_TOKEN not saved")
    return _http("https://api-inference.huggingface.co/models/black-forest-labs/FLUX.1-schnell",
                 json.dumps({"inputs": prompt}).encode(), {"Authorization": "Bearer " + tok, "Content-Type": "application/json"})[0]


PROVIDERS = (("pollinations", _pollinations), ("cloudflare", _cloudflare), ("huggingface", _huggingface))


def run(args, cwd=None):
    action = _s(args, "action")
    if action == "list":
        rows = sorted(OUT.glob("*.*"))[-15:] if OUT.is_dir() else []
        return "\n".join("%s (%d KB)" % (p, p.stat().st_size // 1024) for p in rows) or "(no pictures made yet)"
    if action != "generate":
        return "ERROR: unknown action"
    prompt = _s(args, "prompt")
    if len(prompt) < 5:
        return "ERROR: give a real description in 'prompt'"
    try:
        from .. import envkeys
        envkeys.load_env()
    except Exception:
        pass
    w = max(256, min(int(_s(args, "width") or 1024), 1536))
    h = max(256, min(int(_s(args, "height") or 1024), 1536))
    errors = []
    for name, fn in PROVIDERS:
        try:
            data = fn(prompt[:900], w, h)
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            errors.append("%s: %s" % (name, str(e)[:70]))
            continue
        ext = _kind(data)
        if not ext or len(data) < 2048:
            errors.append("%s: did not return a real image" % name)
            continue
        OUT.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", (_s(args, "name") or prompt).lower())[:40].strip("-") or "image"
        path = OUT / ("%s-%s.%s" % (time.strftime("%Y%m%d-%H%M%S"), slug, ext))
        path.write_bytes(data)
        gallery = Path.home() / "storage" / "pictures"
        extra = ""
        if gallery.is_dir():
            (gallery / "AVA").mkdir(exist_ok=True)
            shutil.copy2(str(path), str(gallery / "AVA" / path.name))
            extra = " Also copied to your phone Gallery (folder AVA)."
        return "image saved: %s (%d KB, %s) by %s.%s" % (path, len(data) // 1024, ext, name, extra)
    return "ERROR: no picture was made. " + "; ".join(errors)
