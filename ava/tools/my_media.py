"""Download video or audio, take the audio out of a video, convert, and speech to text."""
import glob
import ipaddress
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from ..packbase import safe_path
from .my_documents import folder

NAME = "media"
TOOLSET = "media"
DESCRIPTION = ('Video and audio. args: {"action": "download|extract_audio|convert|transcribe|info", "url": '
               '"for download", "kind": "video|audio", "path": "file for the other actions", "to": "mp3|m4a|'
               'wav|mp4 for convert"}. Downloads only what the owner asks for.')
NEED_FFMPEG = "ERROR: ffmpeg is missing. In Termux run: pkg install -y ffmpeg"
NEED_YTDLP = "ERROR: yt-dlp is missing (needed for YouTube, Facebook etc). In Termux run: pip install -U yt-dlp"
MEDIA = (".mp4", ".mp3", ".m4a", ".webm", ".wav", ".ogg", ".opus", ".mkv", ".mov", ".aac", ".flac", ".3gp")


def ytdlp():
    if shutil.which("yt-dlp"):
        return ["yt-dlp"]
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, "-m", "yt_dlp"]
    except ImportError:
        return None


def public_url(url):
    parts = urllib.parse.urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("give a full http(s) link")
    for info in socket.getaddrinfo(parts.hostname, None):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError("links to this device or home network are not downloaded")


def run_cmd(argv, seconds=1800):
    done = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          stdin=subprocess.DEVNULL, timeout=seconds)
    return done.returncode, done.stdout.decode("utf-8", "replace")


def download(url, kind):
    public_url(url)
    out = folder()
    out.mkdir(parents=True, exist_ok=True)
    name = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(url).path))
    if name.lower().endswith(MEDIA):
        path = out / name[-100:]
        if path.exists():
            path = out / ("%d_%s" % (time.time(), name[-90:]))
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ava"}), timeout=60) as r:
            with open(str(path), "wb") as f:
                shutil.copyfileobj(r, f)
        if kind == "audio" and path.suffix.lower() in (".mp4", ".mkv", ".mov", ".webm", ".3gp"):
            return extract(path)
        return "saved: %s (%.1f MB)" % (path, path.stat().st_size / 1e6)
    tool = ytdlp()
    if not tool:
        return NEED_YTDLP
    if kind == "audio" and not shutil.which("ffmpeg"):
        return NEED_FFMPEG
    before = set(glob.glob(str(out / "*")))
    extra = ["-x", "--audio-format", "mp3"] if kind == "audio" else [
        "-f", "best[height<=720][ext=mp4]/best[height<=720]/best"]
    code, log = run_cmd(tool + extra + ["--no-playlist", "--restrict-filenames",
                                        "-o", str(out / "%(title).80s.%(ext)s"), "--", url])
    new = sorted(set(glob.glob(str(out / "*"))) - before)
    if code or not new:
        return "ERROR: download failed: " + log.strip()[-400:]
    return "\n".join("saved: %s (%.1f MB)" % (p, os.path.getsize(p) / 1e6) for p in new)


def convert(path, to):
    if not shutil.which("ffmpeg"):
        return NEED_FFMPEG
    to = str(to or "mp3").lower().strip(".")
    if to not in ("mp3", "m4a", "wav", "mp4"):
        return "ERROR: 'to' must be mp3, m4a, wav or mp4"
    folder().mkdir(parents=True, exist_ok=True)
    out = folder() / (path.stem + "." + to)
    if out.exists():
        out = folder() / ("%s_%d.%s" % (path.stem, time.time(), to))
    argv = ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(path)]
    if to != "mp4":
        argv.append("-vn")
    code, log = run_cmd(argv + [str(out)])
    if code or not out.exists():
        return "ERROR: ffmpeg failed: " + log.strip()[-300:]
    return "saved: %s (%.1f MB)" % (out, out.stat().st_size / 1e6)


def extract(path):
    return convert(path, "mp3")


def transcribe(path):
    """A speech model on the phone (whisper.cpp) if present, else the cloud model in AVA."""
    local = shutil.which("whisper-cli")
    models = glob.glob(os.path.expanduser("~/.ava/whisper/*.bin"))
    if local and models and shutil.which("ffmpeg"):
        wav = str(path) + ".16k.wav"
        try:
            run_cmd(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(path),
                     "-ar", "16000", "-ac", "1", wav])
            code, log = run_cmd([local, "-m", sorted(models)[0], "-f", wav, "-l", "auto", "-nt"])
        finally:
            if os.path.exists(wav):
                os.remove(wav)
        if not code:
            return log.strip()[-6000:]
    try:
        from . import mediakit
        return mediakit._transcribe(path)[:6000]
    except Exception as error:
        return ("ERROR: speech to text needs a speech model and none is available (%s). Add a Groq or "
                "OpenAI key in AVA, or install whisper.cpp with a model in ~/.ava/whisper/." % str(error)[:150])


def check(args):
    if args.get("action") not in ("download", "extract_audio", "convert", "transcribe", "info"):
        return "deny", "unknown action"
    return "safe", "works on media in the AVA folder"


def summarize(args):
    return "%s %s" % (args.get("action"), args.get("url") or args.get("path"))


def run(args, cwd=None):
    action = args.get("action")
    try:
        if action == "download":
            return download(str(args.get("url", "")).strip(), str(args.get("kind", "video")))
        path = safe_path(args.get("path"), cwd) if not str(args.get("path", "")).startswith("/sdcard/") \
            else Path(args["path"]).resolve()
        if not path.is_file() or path.suffix.lower() not in MEDIA:
            return "ERROR: give an existing audio or video file"
        if action == "extract_audio":
            return extract(path)
        if action == "convert":
            return convert(path, args.get("to"))
        if action == "transcribe":
            return transcribe(path)
        if not shutil.which("ffprobe"):
            return NEED_FFMPEG
        return run_cmd(["ffprobe", "-v", "error", "-show_entries", "format=duration,size,format_name",
                        "-of", "default=noprint_wrappers=1", str(path)], 60)[1].strip()
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        return "ERROR: %s" % e
