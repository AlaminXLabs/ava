"""Small models on this device (llama.cpp): pick a number, it installs and runs."""
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request

from .cronlib import HOME

DIR = HOME / "models"
STATE = DIR / "state.json"
PORT = 8789
URL = "http://127.0.0.1:%d" % PORT
MODELS = [
    ("Gemma 3 270M (খুব হালকা)", "gguf-org/gemma-3-270m-gguf", "q4", "~290MB, RAM 1GB"),
    ("SmolLM2 360M Q4 (ইংরেজি)", "bartowski/SmolLM2-360M-Instruct-GGUF", "q4_k_m", "~270MB, RAM 1GB"),
    ("Qwen3 0.6B (বাংলা, সবচেয়ে উপযোগী)", "unsloth/Qwen3-0.6B-GGUF", "q4_k_m", "~400MB, RAM 1.5GB"),
    ("LFM2.5 1.2B Thinking (যুক্তি)", "LiquidAI/LFM2.5-1.2B-Thinking-GGUF", "q4_k_m", "~730MB, RAM 2GB"),
    ("Qwen2.5 Coder 1.5B (কোড)", "bartowski/Qwen2.5-Coder-1.5B-Instruct-GGUF", "q4_k_m", "~1GB, RAM 2.5GB"),
    ("Qwen3 4B (বড়)", "unsloth/Qwen3-4B-GGUF", "q4_k_m", "~2.5GB, RAM 4GB"),
]


def state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def save(**changes):
    DIR.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(dict(state(), **changes)))


def installed():
    name = state().get("file")
    return bool(name and (DIR / name).is_file())


def healthy():
    try:
        with urllib.request.urlopen(URL + "/health", timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def stop():
    pid = state().get("pid")
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            if b"llama-server" in f.read():
                os.kill(pid, signal.SIGTERM)
    except (OSError, TypeError):
        pass
    save(pid=None, running=None)


def start():
    """Start the chosen model if it is not already up. -> True when ready."""
    name = state().get("file")
    if healthy() and state().get("running") == name:
        return True
    if not installed() or not shutil.which("llama-server"):
        return False
    stop()
    light = ["-np", "1", "-t", "4", "--cache-ram", "0", "--no-warmup"]
    tries = (["-c", "4096", "--jinja"] + light, ["-c", "1024"] + light, ["-c", "1024"])
    with open(str(DIR / "server.log"), "wb"):
        pass
    for extra in tries:
        with open(str(DIR / "server.log"), "ab") as log:
            log.write(("\n=== TRY " + " ".join(extra) + "\n").encode())
            log.flush()
            proc = subprocess.Popen(
                ["llama-server", "-m", str(DIR / name), "--host", "127.0.0.1",
                 "--port", str(PORT)] + extra,
                stdout=log, stderr=log, start_new_session=True)
        save(pid=proc.pid, running=name)
        for _ in range(240):
            if proc.poll() is not None:
                break
            if healthy():
                return True
            time.sleep(1)
        code = proc.poll()
        with open(str(DIR / "server.log"), "ab") as log:
            log.write(("=== RESULT " + ("no answer in 240 s" if code is None else
                                         "exit code %d" % code) + "\n").encode())
        stop()
    return False


def _find(repo, quant):
    with urllib.request.urlopen("https://huggingface.co/api/models/%s/tree/main" % repo,
                                timeout=30) as r:
        files = json.loads(r.read().decode())
    whole = [f for f in files if f.get("path", "").endswith(".gguf")
             and "mmproj" not in f["path"] and "-of-" not in f["path"]]
    good = [f for f in whole if "q4_k_m" in f["path"].lower() and quant.startswith("q4")] or \
        [f for f in whole if quant in f["path"].lower()]
    if not good:
        raise ValueError("no %s file in %s" % (quant, repo))
    return min(good, key=lambda f: f.get("size", 0))


def install(number, tell):
    title, repo, quant, _ = MODELS[number - 1]
    return install_repo(title, repo, quant, tell)


def install_repo(title, repo, quant, tell):
    """Download one GGUF model from Hugging Face with live progress, then start it."""
    try:
        info = _find(repo, quant)
        name, size = info["path"].split("/")[-1], info["size"]
        DIR.mkdir(parents=True, exist_ok=True)
        target, part = DIR / name, DIR / (name + ".part")
        if not target.is_file():
            if shutil.disk_usage(str(DIR)).free < size + 500000000:
                return tell("❌ ফোনে যথেষ্ট জায়গা নেই।")
            done = part.stat().st_size if part.is_file() else 0
            tell("⬇️ %s ডাউনলোড হচ্ছে (%d MB)..." % (title, size // 1000000))
            req = urllib.request.Request(
                "https://huggingface.co/%s/resolve/main/%s" % (repo, info["path"]),
                headers={"Range": "bytes=%d-" % done} if done else {})
            with urllib.request.urlopen(req, timeout=60) as r:
                if r.status != 206:
                    done = 0
                shown, mark = 0.0, 10
                with open(str(part), "ab" if done else "wb") as out:
                    while True:
                        chunk = r.read(1 << 18)
                        if not chunk:
                            break
                        out.write(chunk)
                        done += len(chunk)
                        line = "⬇️ %d/%d MB  %d%%" % (done // 1000000, size // 1000000, done * 100 // size)
                        if sys.stdout.isatty():
                            if time.time() - shown > 0.5:
                                shown = time.time()
                                tell(line)
                        elif done * 100 // size >= mark:
                            mark = done * 100 // size + 10
                            tell(line)
            digest = hashlib.sha256()
            with open(str(part), "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    digest.update(chunk)
            want = (info.get("lfs") or {}).get("oid")
            if want and digest.hexdigest() != want:
                part.unlink()
                return tell("❌ ফাইল নষ্ট এসেছে, আবার চেষ্টা করুন।")
            part.rename(target)
        save(file=name, title=title)
        tell("⚙️ সেটআপ ও চালু করছি...")
        tell("✅ %s চলছে।" % title if start() else
             "❌ চালু হয়নি। ~/.ava/models/server.log দেখুন।")
    except (OSError, ValueError, KeyError) as e:
        tell("❌ হয়নি: %s\nআবার চেষ্টা করলে যেখানে থেমেছে সেখান থেকে নামবে।" % str(e)[:200])


def listing():
    lines = ["লোকাল মডেল, ছোট থেকে বড় (ইনস্টল: model 1)। সব মডেল দেখতে Termux-এ: python -m ava.localmodels"]
    for i, (title, _, _, size) in enumerate(MODELS, 1):
        lines.append("%d. %s %s" % (i, title, size))
    return "\n".join(lines) + "\n\n" + status()


def status():
    s = state()
    lines = ["মোড: %s" % s.get("mode", "auto")]
    if installed():
        lines.append("বাছাই: %s (%d MB) %s" % (
            s.get("title"), (DIR / s["file"]).stat().st_size // 1000000,
            "▶️ চলছে" if healthy() else "⏸️ বন্ধ"))
    else:
        lines.append("কোনো মডেল ইনস্টল নেই।")
    other = subprocess.run(["pgrep", "-fa", "llama-server|ollama"], stdout=subprocess.PIPE,
                           universal_newlines=True).stdout.strip()
    lines.append("চলমান প্রসেস:\n" + (other[:600] or "নেই"))
    return "\n".join(lines)


def chat(messages):
    """Plain chat only: small models cannot handle AVA's tool instructions."""
    system = "You are Padma, a helpful assistant. Answer shortly in the user's language."
    first = messages[0]["content"] if messages and messages[0]["role"] == "system" else ""
    if "THE USER'S LINK WAS OPENED" in first:
        system += "\n" + first[first.index("THE USER'S LINK WAS OPENED"):][:3000]
    # LOCAL_LEARN: give the local model what AVA learned
    marks = ("LEARNED ABOUT THIS USER", "PAST MISTAKES", "ANSWERS THE USER LIKED")
    spots = [first.find(x) for x in marks if x in first]
    if spots:
        system += "\n" + first[min(spots):][:1500]
    # LOCAL_LIBRARY
    if "LIBRARY EXAMPLES" in first:
        system += "\n" + first[first.index("LIBRARY EXAMPLES"):][:2200]
    out = []
    for m in [m for m in messages if m["role"] != "system"][-6:]:
        text = str(m["content"])[:1500]
        if out and out[-1]["role"] == m["role"]:
            out[-1]["content"] += "\n" + text
        else:
            out.append({"role": m["role"], "content": text})
    while out and out[0]["role"] != "user":
        out.pop(0)
    if not out:
        out = [{"role": "user", "content": "hello"}]
    out[0] = {"role": "user", "content": system + "\n\n" + out[0]["content"]}
    if "Qwen3" in str(state().get("file")):
        out[-1] = dict(out[-1], content=out[-1]["content"] + " /no_think")
    req = urllib.request.Request(
        URL + "/v1/chat/completions",
        data=json.dumps({"messages": out, "max_tokens": 512, "temperature": 0.4}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        reply = json.loads(r.read().decode())["choices"][0]["message"]["content"] or ""
    reply = re.sub(r"(?s)<think>.*?</think>", "", reply).strip()
    return "📱 " + (reply or "উত্তর তৈরি করতে পারিনি।")


# LOCAL_HELPER: search online for the small model
from . import localhelper as _localhelper
_plain_chat = chat


def chat(messages):
    return _localhelper.chat(messages, _plain_chat)
