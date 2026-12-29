"""Lets AVA build an APK after writing code on GitHub."""
import re
import threading

from .. import apk, config
from ..providers import telegram as tg

NAME = "apkbuild"
TOOLSET = "planning"
DESCRIPTION = (
    'Build an APK from a GitHub repo. args: {"repo": "name or owner/name"}. The repo needs '
    "an Android Gradle project, or a web app with index.html in its root. The download "
    "link is sent to the user later; do not invent one."
)


def check(args):
    if re.fullmatch(r"[\w.-]+(/[\w.-]+)?", str(args.get("repo", ""))):
        return "ask", "adds a build workflow and releases the APK on GitHub"
    return "deny", "repo name required"


def summarize(args):
    return "build APK: %s" % args.get("repo")


def run(args, cwd=None):
    t = config.load().get("telegram") or {}

    def tell(message):
        for uid in t.get("allowed_user_ids") or []:
            tg.send_message(t.get("token"), uid, message)

    threading.Thread(target=apk.build, args=(str(args["repo"]), tell), daemon=True).start()
    return "Build started. The user gets the link or the error in Telegram."
