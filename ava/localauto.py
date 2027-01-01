"""Make the on-device model run: try it, fall back to a smaller one, start when credit is gone."""
import shutil
import sys

from . import config, localllm
from .providers import openrouter as orr
from .providers import pool

SMALL = ("Qwen3 0.6B", "unsloth/Qwen3-0.6B-GGUF", "q4_k_m")


def why():
    try:
        text = (localllm.DIR / "server.log").read_text(errors="replace")
    except OSError:
        return "no log"
    if "exit code -9" in text:
        return "Android stopped it: not enough free RAM. Close other apps."
    return "\n".join(text.strip().splitlines()[-8:])


def repair():
    if not shutil.which("llama-server"):
        return print("llama-server is missing. Run: pkg install llama-cpp")
    print("Starting the chosen model, please wait...")
    if localllm.installed() and localllm.start():
        return print("MODEL RUNNING:", localllm.state().get("title"))
    print("It did not start.\n" + why())
    files = sorted((p for p in localllm.DIR.glob("*.gguf") if p.stat().st_size < 700000000),
                   key=lambda p: -p.stat().st_size)
    for path in files:
        print("Trying a smaller installed model:", path.name)
        localllm.save(file=path.name, title=path.stem)
        if localllm.start():
            return print("MODEL RUNNING:", path.stem)
    print("Downloading a small model (about 400 MB)...")
    localllm.install_repo(*SMALL, tell=print)
    if not localllm.healthy():
        print("Still not running:\n" + why())


def at_start():
    """Once, when AVA starts: if no cloud model answers, start the local one."""
    if not localllm.installed():
        return
    try:
        pool._cloud_chat(config.load(), [{"role": "user", "content": "Reply: ok"}])
        print("cloud model works; local model stays off")
    except orr.ProviderError as error:
        print("cloud model failed (%s); starting local model" % str(error)[:120])
        print("local model running" if localllm.start() else why())


if __name__ == "__main__":
    if sys.argv[1:] == ["start"]:
        at_start()
        import time
        while True:  # stay alive so ava-run does not restart it
            time.sleep(3600)
    repair()
