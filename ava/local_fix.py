"""Run the model that is already downloaded: try settings one by one and keep the one that works.

Put this file in ~/ava/ava/ and run:  cd ~/ava && python -m ava.local_fix
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

from . import localllm

LOG = localllm.DIR / "fix.log"
HOOK_MARK = "# WORKING_FLAGS"
HOOK = '''

# WORKING_FLAGS: use the settings that local_fix found to work on this phone
_plain_start = start


def start():
    name, flags = state().get("file"), state().get("flags")
    if healthy() and state().get("running") == name:
        return True
    if flags and installed() and shutil.which("llama-server"):
        stop()
        with open(str(DIR / "server.log"), "wb") as log:
            proc = subprocess.Popen(["llama-server", "-m", str(DIR / name), "--host", "127.0.0.1",
                                     "--port", str(PORT)] + flags,
                                    stdout=log, stderr=log, start_new_session=True)
        save(pid=proc.pid, running=name)
        for _ in range(300):
            if proc.poll() is not None:
                break
            if healthy():
                return True
            time.sleep(1)
        stop()
    return _plain_start()
'''


def free_mb():
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError):
        pass
    return 0


def output(command):
    try:
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        return done.returncode, done.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError) as error:
        return -1, str(error)


def tail(lines=12):
    try:
        return "\n".join(LOG.read_text(errors="replace").strip().splitlines()[-lines:])
    except OSError:
        return "(no log)"


def valid(path):
    try:
        with open(str(path), "rb") as f:
            return f.read(4) == b"GGUF"
    except OSError:
        return False


def settings(help_text):
    """Processor-only first (a crash, code -11, often comes from the graphics or loading part)."""
    cpu = []
    for flag, value in (("--device", "none"), ("--gpu-layers", "0"), ("--fit", "off"),
                        ("--cache-ram", "0")):
        if flag in help_text:
            cpu += [flag, value]
    for flag in ("--no-warmup", "--no-repack", "--no-direct-io"):
        if flag in help_text:
            cpu.append(flag)
    small = ["-c", "1024", "-t", "4", "-np", "1", "-b", "128", "-ub", "128"]
    mmap = ["--mmap"] if "--mmap" in help_text else []
    return [
        small + cpu + mmap,
        ["-c", "512", "-t", "2", "-np", "1", "-b", "64", "-ub", "64"] + cpu + mmap,
        small + cpu + (["--no-mmap"] if "--no-mmap" in help_text else []),
        ["-c", "512", "-t", "1"] + cpu,
        ["-c", "512"],
    ]


def small_model():
    """Finish or start the download of a model that fits a small phone."""
    info = localllm._find("unsloth/Qwen3-0.6B-GGUF", "q4_k_m")
    name, size = info["path"].split("/")[-1], info["size"]
    target, part = localllm.DIR / name, localllm.DIR / (name + ".part")
    if target.is_file():
        return target
    done = part.stat().st_size if part.is_file() else 0
    if shutil.disk_usage(str(localllm.DIR)).free < size - done + 500000000:
        raise ValueError("not enough free storage")
    headers = {"Range": "bytes=%d-" % done} if done else {}
    url = "https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/main/" + info["path"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as reply:
        if reply.status != 206:
            done = 0
        shown = 0.0
        with open(str(part), "ab" if done else "wb") as out:
            for chunk in iter(lambda: reply.read(1 << 18), b""):
                out.write(chunk)
                done += len(chunk)
                if time.time() - shown > 2:
                    shown = time.time()
                    print("  %d of %d MB" % (done // 1000000, size // 1000000), flush=True)
    if part.stat().st_size < size:
        raise ValueError("download stopped early; run again to continue")
    part.rename(target)
    return target


def try_model(path, choices):
    print("\nModel: %s (%d MB) | free RAM: %d MB" % (path.name, path.stat().st_size // 1000000, free_mb()))
    if path.stat().st_size // 1000000 > free_mb():
        print("This model is bigger than the free RAM, so it may not run.")
    for number, flags in enumerate(choices, 1):
        print(" try %d of %d" % (number, len(choices)), flush=True)
        proc, result = serve(path, flags)
        print("  ", result)
        if not proc:
            continue
        try:
            answer = ask()
        except (OSError, ValueError, KeyError, IndexError) as error:
            print("   it started but could not answer:", error)
            proc.kill()
            proc.wait()
            continue
        keep(path, flags, proc)
        print("\nMODEL RUNNING: %s\nTest answer: %s" % (path.name, answer[:300]))
        print("AVA uses it by itself when cloud credit ends. To use only this model, send in Telegram: local on")
        return True
    return False


def serve(path, flags):
    """-> (process or None, what happened)."""
    with open(str(LOG), "ab") as log:
        log.write(("\n=== %s %s\n" % (path.name, " ".join(flags))).encode())
        log.flush()
        proc = subprocess.Popen(["llama-server", "-m", str(path), "--host", "127.0.0.1",
                                 "--port", str(localllm.PORT)] + flags,
                                stdout=log, stderr=log, start_new_session=True)
    began = time.time()
    while time.time() - began < 300:
        if proc.poll() is not None:
            code = proc.returncode
            names = {-9: "Android killed it (not enough RAM)", -11: "it crashed (code -11)"}
            return None, names.get(code, "it stopped with code %d" % code)
        if localllm.healthy():
            return proc, "started"
        time.sleep(2)
        if int(time.time() - began) % 20 < 2:
            print("   loading... %d s" % (time.time() - began), flush=True)
    proc.kill()
    return None, "no answer in 300 s"


def ask():
    body = json.dumps({"messages": [{"role": "user", "content": "Say hello in one short sentence."}],
                       "max_tokens": 40}).encode()
    request = urllib.request.Request(localllm.URL + "/v1/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as reply:
        message = json.loads(reply.read().decode())["choices"][0]["message"]
    return (message.get("content") or message.get("reasoning_content") or "").strip()


def keep(path, flags, proc):
    localllm.save(file=path.name, title=path.stem, flags=flags, pid=proc.pid, running=path.name,
                  mode="auto")
    source = localllm.__file__
    with open(source, encoding="utf-8") as f:
        text = f.read()
    if HOOK_MARK not in text:
        text = text.rstrip("\n") + "\n" + HOOK
        compile(text, source, "exec")
        with open(source, "w", encoding="utf-8") as f:
            f.write(text)


def main():
    if not shutil.which("llama-server"):
        return print("llama-server is missing. Run: pkg install llama-cpp")
    code, version = output(["llama-server", "--version"])
    if code:
        print("llama-server itself does not run (code %d):\n%s" % (code, version[-600:]))
        return print("Fix: pkg update && pkg upgrade -y && pkg reinstall llama-cpp")
    for part in localllm.DIR.glob("*.part"):
        print("Unfinished download:", part.name, "(%d MB)" % (part.stat().st_size // 1000000))
    models = sorted((p for p in localllm.DIR.glob("*.gguf")), key=lambda p: -p.stat().st_size)
    if not models and not list(localllm.DIR.glob("*.part")):
        return print("No finished model in %s. Download again: python -m ava.localmodels" % localllm.DIR)
    print("Downloaded models:")
    for path in models:
        print("  %s  %d MB %s" % (path.name, path.stat().st_size // 1000000,
                                  "" if valid(path) else "(DAMAGED)"))
    print(output(["sh", "-c", "dpkg -l 2>/dev/null | grep -iE 'llama|ggml' | awk '{print $2, $3}'"])[1].strip())
    print(version.strip().splitlines()[0] if version.strip() else "")
    if shutil.which("termux-wake-lock"):
        subprocess.call(["termux-wake-lock"])
    localllm.stop()
    subprocess.call("pkill -x llama-server", shell=True)
    time.sleep(2)
    choices = settings(output(["llama-server", "--help"])[1])
    LOG.write_text("")
    for path in filter(valid, models):
        if try_model(path, choices):
            return
    print("\nThe downloaded model did not run. Now trying a much smaller one (about 400 MB).")
    try:
        small = small_model()
        if small not in models and try_model(small, choices):
            return
    except (OSError, ValueError, KeyError) as error:
        print("Could not get the small model:", error)
    print("\nNo setting worked. Send me everything above and these lines:\n")
    print(tail(25))


if __name__ == "__main__":
    sys.exit(main())
