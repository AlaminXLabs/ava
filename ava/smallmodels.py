"""Small local models.

    python -m ava.smallmodels               list
    python -m ava.smallmodels install 1     download, set up and start
    python -m ava.smallmodels delete        delete the model now in use
    python -m ava.smallmodels delete all    delete every local model
    python -m ava.smallmodels on | off      start with AVA, or not
"""
import sys
import time

from . import backup, localllm

MODELS = (
    ("SmolLM2 135M Q8", "bartowski/SmolLM2-135M-Instruct-GGUF", "q8_0", "145 MB, শুধু ইংরেজি, খুব দুর্বল"),
    ("SmolLM2 135M Q4", "bartowski/SmolLM2-135M-Instruct-GGUF", "q4_k_m", "105 MB, শুধু ইংরেজি, আরও দুর্বল"),
    ("Granite 4.0 350M Q3", "unsloth/granite-4.0-350m-GGUF", "q3_k_s", "195 MB, ইংরেজি, ছোট কাজ"),
    ("LFM2 350M Q4", "LiquidAI/LFM2-350M-GGUF", "q4_k_m", "229 MB, মূলত ইংরেজি"),
    ("SmolLM2 360M Q4", "bartowski/SmolLM2-360M-Instruct-GGUF", "q4_k_m", "270 MB, ইংরেজি"),
    ("Gemma 3 270M", "gguf-org/gemma-3-270m-gguf", "q4", "290 MB, খুব হালকা"),
    ("Qwen3 0.6B", "unsloth/Qwen3-0.6B-GGUF", "q4_k_m", "400 MB, বাংলা বোঝে (এই তালিকায় সবচেয়ে ভালো)"),
)


def listing():
    for number, (title, _, _, note) in enumerate(MODELS, 1):
        print("%d. %-22s %s" % (number, title, note))
    print("\n" + localllm.status())


def delete(everything=False):
    name = localllm.state().get("file")
    files = sorted(localllm.DIR.glob("*.gguf*")) if everything else (
        [p for p in (localllm.DIR / name, localllm.DIR / (name + ".part")) if p.is_file()] if name else [])
    if not files:
        print("মুছে ফেলার মতো কোনো মডেল নেই।")
        return
    localllm.stop()
    for path in files:
        size = path.stat().st_size // 1000000
        path.unlink()
        print("মুছলাম: %s (%d MB)" % (path.name, size))
    if everything or name not in [p.name for p in localllm.DIR.glob("*.gguf")]:
        localllm.save(file=None, title=None)


def ready():
    return localllm.installed() and localllm.state().get("autostart", True)


def serve():
    """Kept running by ava-run: the model starts with AVA and comes back if it stops."""
    said = False
    while True:
        if ready():
            if backup.connect():
                if not said:
                    print("local model running and connected: %s" % backup.title(), flush=True)
                    said = True
            else:
                said = False
                print("local model did not start: %s" % backup.why(), flush=True)
        time.sleep(60)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if not a:
        listing()
    elif a == ["serve"]:
        serve()
    elif a[0] == "install" and len(a) == 2 and a[1].isdigit() and 1 <= int(a[1]) <= len(MODELS):
        title, repo, quant, _ = MODELS[int(a[1]) - 1]
        localllm.stop()
        localllm.save(autostart=True)
        localllm.install_repo(title, repo, quant, print)
        return 0 if localllm.healthy() else 1
    elif a in (["delete"], ["delete", "all"]):
        delete(len(a) == 2)
    elif a in (["on"], ["off"]):
        localllm.save(autostart=a[0] == "on")
        if a[0] == "off":
            localllm.stop()
        print("OK. Restart ava-run.")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
