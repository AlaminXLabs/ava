import importlib
import importlib.util
import json
import pkgutil

from ..cronlib import HOME

try:
    from . import skills
except Exception:
    skills = None


def _discover():
    """Every module in this folder that defines NAME and run() is a built-in tool."""
    found = []
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda i: i.name):
        if info.name.startswith("_"):
            continue
        try:
            mod = importlib.import_module("." + info.name, __name__)
        except Exception as e:
            print("warning: tool %s failed to load: %s" % (info.name, e))
            continue
        if getattr(mod, "NAME", None) and callable(getattr(mod, "run", None)):
            found.append(mod)
    return tuple(found)


BUILTIN = _discover()
USER_DIR = HOME / "user_tools"


class _UserTool(object):
    """Wraps a user-made tool so it always has check, summarize and run."""

    def __init__(self, mod):
        self._m = mod
        self.NAME = mod.NAME
        self.DESCRIPTION = str(mod.DESCRIPTION) + " (user-made tool)"

    def check(self, args):
        f = getattr(self._m, "check", None)
        try:
            return f(args) if f else ("ask", "user-made tool")
        except Exception:
            return "ask", "user-made tool"

    def summarize(self, args):
        f = getattr(self._m, "summarize", None)
        try:
            return f(args) if f else "%s %s" % (self.NAME, json.dumps(args)[:200])
        except Exception:
            return self.NAME

    def run(self, args, cwd=None):
        try:
            return str(self._m.run(args, cwd))
        except Exception as e:
            return "ERROR: tool crashed: %s: %s" % (type(e).__name__, e)


class Registry(dict):
    def __init__(self):
        dict.__init__(self, ((m.NAME, m) for m in BUILTIN))
        self._mtimes = {}
        self.errors = {}

    def refresh(self):
        seen = set()
        if USER_DIR.is_dir():
            for p in sorted(USER_DIR.glob("*.py")):
                name = p.stem
                seen.add(name)
                mt = p.stat().st_mtime
                if self._mtimes.get(name) == mt and dict.__contains__(self, name):
                    continue
                self._load(name, p, mt)
        for name in list(self._mtimes):
            if name not in seen:
                dict.pop(self, name, None)
                self._mtimes.pop(name, None)
                self.errors.pop(name, None)

    def _load(self, name, path, mt):
        try:
            if name in [m.NAME for m in BUILTIN]:
                raise ValueError("name is reserved")
            _scan_or_raise(path)
            spec = importlib.util.spec_from_file_location("ava_user_tool_" + name, str(path))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if getattr(mod, "NAME", None) != name:
                raise ValueError("NAME must be exactly '%s'" % name)
            if not isinstance(getattr(mod, "DESCRIPTION", None), str):
                raise ValueError("DESCRIPTION string missing")
            if not callable(getattr(mod, "run", None)):
                raise ValueError("run(args, cwd=None) missing")
            dict.__setitem__(self, name, _UserTool(mod))
            self.errors.pop(name, None)
            self._mtimes[name] = mt
        except Exception as e:
            dict.pop(self, name, None)
            self.errors[name] = "%s: %s" % (type(e).__name__, e)
            self._mtimes[name] = mt

    def get(self, key, default=None):
        if not dict.__contains__(self, key):
            self.refresh()
        return dict.get(self, key, default)

    def __contains__(self, key):
        if not dict.__contains__(self, key):
            self.refresh()
        return dict.__contains__(self, key)


def _scan_or_raise(path):
    """Refuse to load a user tool whose code the safety scan blocks."""
    import os
    if os.environ.get("AVA_TOOL_SCAN", "").lower() == "off":
        return
    from ..core import codescan
    verdict, found = codescan.scan(path.read_text())
    if verdict == "block":
        raise ValueError("blocked by safety scan: " + "; ".join(
            "line %s %s" % (f.line, f.rule) for f in found[:3]))


REGISTRY = Registry()


def describe():
    REGISTRY.refresh()
    from .. import toolsets
    text = "\n".join("- %s: %s" % (n, m.DESCRIPTION) for n, m in REGISTRY.items()
                     if toolsets.usable(n, m)[0])
    if skills:
        text += skills.prompt_block()
    return text


from ..core import selfguard
selfguard.install(BUILTIN)

selfguard.open_source(BUILTIN)


# REMINDER_TOOLS
from . import my_calendar as _my_calendar, my_timer as _my_timer, wa_updates as _wa_updates
for _m in (_my_calendar, _my_timer, _wa_updates):
    REGISTRY[_m.NAME] = _m
try:
    from .. import fast2 as _fast2
    _fast2.WORDS.update({"calendar": r"ক্যালেন্ডার|তারিখ|calendar|আগামী|কাল|মাস",
                         "timer": r"টাইমার|অ্যালার্ম|মনে করি|প্রতিদিন|সকাল|timer|remind|alarm|daily",
                         "wa_updates": r"আপডেট|রিপ্লাই|উত্তর দিয়েছে|reply|update"})
except (ImportError, AttributeError):
    pass


# UPDATE_TOOL
from . import my_updates as _my_updates
REGISTRY[_my_updates.NAME] = _my_updates


# POWER_TOOLS
from . import my_accounts as _my_accounts, my_documents as _my_documents, my_media as _my_media
for _m in (_my_accounts, _my_documents, _my_media):
    REGISTRY[_m.NAME] = _m
try:
    from .. import fast2 as _fast2
    _fast2.WORDS["documents"] = r"file|document|docx|pdf|zip|jsonl|txt|csv|ফাইল|ডকুমেন্ট|বানাও|তৈরি"
    _fast2.WORDS["media"] = r"video|audio|mp3|mp4|download|youtube|facebook|ভিডিও|অডিও|ডাউনলোড|গান|ভয়েস"
    _fast2.WORDS["accounts"] = r"github|গিটহাব|repo|রিপো|account|অ্যাকাউন্ট|একাউন্ট"
except (ImportError, AttributeError):
    pass


# SPEED_TOOL
from . import my_research as _my_research
REGISTRY[_my_research.NAME] = _my_research
try:
    from .. import fast2 as _fast2
    _fast2.WORDS["research"] = r"search|news|price|latest|research|খোঁজ|খুঁজ|খবর|দাম|গবেষণা|তথ্য"
except (ImportError, AttributeError):
    pass


# CONTROL_TOOL
from . import my_control as _my_control
REGISTRY[_my_control.NAME] = _my_control
try:
    from .. import fast2 as _fast2
    _fast2.WORDS["control"] = (r"task|camera|cam|speed|timer|remind|model|github|restart|কাজ|ক্যামেরা|গতি|"
                               r"টাইমার|মডেল|গিটহাব|প্রতিদিন|সহকারী")
except (ImportError, AttributeError):
    pass


# HANDY_TOOL
from . import my_handy as _my_handy
REGISTRY[_my_handy.NAME] = _my_handy
try:
    from .. import fast2 as _fast2
    _fast2.WORDS["handy"] = (r"site|website|ssl|dns|ip|port|speed|rss|link|ram|storage|battery|wifi|notify|torch|"
                             r"note|habit|diff|merge|split|subtitle|password|ওয়েবসাইট|ব্যাটারি|নোট|টর্চ|স্টোরেজ|অভ্যাস")
except (ImportError, AttributeError):
    pass


# CONVERT_TOOL
from . import my_convert as _my_convert
REGISTRY[_my_convert.NAME] = _my_convert
try:
    from .. import fast2 as _fast2
    _fast2.WORDS["convert"] = (r"convert|কনভার্ট|রূপান্তর|কাঠা|বিঘা|শতক|ভরি|তোলা|মণ|সের|ফুট|ইঞ্চি|মিটার|কেজি|"
                               r"মাইল|লিটার|katha|bigha|sqft|kg|km|mile|inch|gallon")
except (ImportError, AttributeError):
    pass


# PROMOTE: approved tools and skills are part of the source
from .. import promote as _promote
from .. import skill_learning as _skill_learning
from . import maketool as _maketool
_promote.attach(_maketool, _skill_learning)
_promote.load_into(REGISTRY, _UserTool)
