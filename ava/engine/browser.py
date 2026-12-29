"""Full browser for pages that only show their text after JavaScript runs (needs chromium)."""
import os
import shutil
import subprocess
import tempfile


def binary():
    if os.environ.get("AVA_BROWSER") == "0":
        return None
    return shutil.which("chromium-browser") or shutil.which("chromium")


def render(url, seconds=30):
    """-> the finished HTML of a public page, or '' if it cannot be rendered."""
    program = binary()
    if not program:
        return ""
    from ..tools import web
    try:
        web._public(url)  # never open local or private addresses
    except (OSError, ValueError):
        return ""
    with tempfile.TemporaryDirectory() as profile:
        try:
            done = subprocess.run(
                [program, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-extensions",
                 "--user-data-dir=" + profile, "--virtual-time-budget=8000",
                 "--host-resolver-rules=MAP localhost ~NOTFOUND, MAP 127.0.0.1 ~NOTFOUND",
                 "--dump-dom", url],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=seconds)
        except (OSError, subprocess.TimeoutExpired):
            return ""
    return done.stdout.decode("utf-8", "replace")[:2_000_000]
