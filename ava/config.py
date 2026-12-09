import json
import os
from pathlib import Path

HOME = Path(os.environ.get("AVA_HOME", str(Path.home() / ".ava")))
CONFIG_FILE = HOME / "config.json"

DEFAULTS = {
    "provider": "openrouter",
    "language": "en",
    "openrouter": {"api_key": "", "model": ""},
    "github": {"token": "", "user": ""},
    "telegram": {"token": "", "allowed_user_ids": []},
}


def load():
    cfg = json.loads(json.dumps(DEFAULTS))
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text())
        except json.JSONDecodeError:
            data = {}
        for k, v in data.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


def save(cfg):
    HOME.mkdir(parents=True, exist_ok=True)
    os.chmod(HOME, 0o700)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2))
    os.chmod(tmp, 0o600)
    tmp.replace(CONFIG_FILE)
