"""Remembers which source files AVA itself changed, so they are never uploaded."""
import json
import os

from .cronlib import HOME

FILE = HOME / "whatsapp" / "ai_edits.json"
TOP = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def all_files():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return []


def _save(files):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(sorted(set(files))))


def note(path):
    _save(all_files() + [os.path.relpath(os.path.realpath(path), TOP)])


def allow(name):
    """The owner says this file may be uploaded after all."""
    left = [f for f in all_files() if f != name]
    found = len(left) != len(all_files())
    _save(left)
    return found
