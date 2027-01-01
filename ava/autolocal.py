"""When the cloud AI fails or has no credit, use the on-device model; go back when it works."""
import re
import time


CREDIT = re.compile(r"credit|quota|insufficient|payment|billing|402|429|limit|401|403", re.I)
STATE = {"cloud_off": 0.0, "broken": 0.0, "local": False}


def local_ready():
    """Start the local model; after a failure wait 10 minutes before trying again."""
    if time.time() < STATE["broken"]:
        return False
    try:
        if localllm.start():
            return True
    except (OSError, ValueError, KeyError):
        pass
    STATE["broken"] = time.time() + 600
    return False


def attach(pool):
    plain = pool.chat

    def chat(cfg, messages, notify=None):
        if localllm.state().get("mode", "auto") != "auto" or not localllm.installed():
            return plain(cfg, messages, notify)

        def on_phone():
            try:
                return localllm.chat(messages)
            except (OSError, ValueError, KeyError, IndexError):
                return None

        if time.time() < STATE["cloud_off"] and local_ready():
            reply = on_phone()
            if reply:
                return reply
        try:
            reply = pool._cloud_chat(cfg, messages, notify)
            if STATE["local"]:
                STATE["local"], STATE["cloud_off"] = False, 0.0
                if notify:
                    notify("[switch] cloud AI works again")
            return reply
        except orr.ProviderError as error:
            reply = on_phone() if local_ready() else None
            if not reply:
                raise orr.ProviderError("%s | the local model did not start" % str(error)[:300])
            STATE["cloud_off"] = time.time() + (1800 if CREDIT.search(str(error)) else 120)
            if not STATE["local"]:
                STATE["local"] = True
                reply = ("ক্লাউড AI কাজ করছে না, তাই এখন ফোনের লোকাল মডেল উত্তর দিচ্ছে "
                         "(এটা tool চালাতে পারে না)।\n\n" + reply)
                if notify:
                    notify("[switch] cloud AI failed, using the local model")
            return reply

    pool.chat = chat


# NO_CIRCLE: imported after the hooks above exist
from . import localllm
from .providers import openrouter as orr
