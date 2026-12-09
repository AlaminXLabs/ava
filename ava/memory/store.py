import json
import os

from .. import config

HISTORY_FILE = config.HOME / "history.json"
MAX_SAVED = 200


def load_history():
    if not HISTORY_FILE.exists():
        return []
    try:
        data = json.loads(HISTORY_FILE.read_text())
    except (ValueError, OSError):
        return []
    if not isinstance(data, list):
        return []
    return [
        m for m in data
        if isinstance(m, dict) and "role" in m and "content" in m
    ]


def save_history(history):
    config.HOME.mkdir(parents=True, exist_ok=True)
    tmp = HISTORY_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(history[-MAX_SAVED:], ensure_ascii=False))
    os.chmod(tmp, 0o600)
    tmp.replace(HISTORY_FILE)


def clear_history():
    if HISTORY_FILE.exists():
        HISTORY_FILE.unlink()
