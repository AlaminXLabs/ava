"""Understands tool calls that models write in slightly wrong formats."""
import json
import re

from .. import tools

TAG_RE = re.compile(r"<tool>\s*(?=\{)")
NAMED_RE = re.compile(r"\A\s*<([A-Za-z_][\w-]*)>\s*(?=\{)")
DECODER = json.JSONDecoder(strict=False)


def _decode(text, pos):
    try:
        obj = DECODER.raw_decode(text, pos)[0]
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def wrap(original):
    def parse(reply):
        m = TAG_RE.search(reply)
        if m:
            call = _decode(reply, m.end())
            if call is None or not isinstance(call.get("name"), str):
                return None, None, "bad"
            args = call.get("args", {})
            return call["name"], args if isinstance(args, dict) else {}, None
        m = NAMED_RE.match(reply)
        if m and m.group(1) in tools.REGISTRY:
            name = m.group(1)
            call = _decode(reply, m.end())
            if call is None:
                return None, None, "bad"
            inner = call.get("args")
            if isinstance(inner, dict) and set(call) <= {"name", "args"}:
                return name, inner, None
            return name, call, None
        return original(reply)
    return parse


# ------------------------------------------------ FIX: <|tool_call|> text must run, not show in chat
CALL_TAG = re.compile(r"<\|?/?tool_call[^>]*>")


def _wrap_tagged(original):
    inner = _plain_wrap(original)

    def parse(reply):
        text = reply.strip()
        if not CALL_TAG.match(text):
            return inner(reply)
        at = text.find("{")
        call = _decode(text, at) if at >= 0 else None
        if call:
            if call.get("name") in tools.REGISTRY and isinstance(call.get("args"), dict):
                return call["name"], call["args"], None
            if call.get("action") == "generate" and call.get("prompt"):
                return "image", call, None
        return None, None, "bad"  # the model is told to write the call again, correctly
    return parse


_plain_wrap, wrap = wrap, _wrap_tagged
