import json
import re
import time

from .. import tools
from ..providers import openrouter as orr

try:
    from .. import memorydb
except Exception:
    memorydb = None
try:
    from .. import evolve
except Exception:
    evolve = None

TOOL_RE = re.compile(r"<tool>(.*?)</tool>", re.S)
ALT_RE = re.compile(r"<function=(\w+)>(.*?)(?:</function>|\Z)", re.S)
PARAM_RE = re.compile(r"<parameter=(\w+)>\s*(.*?)\s*(?:</parameter>|(?=<parameter=)|\Z)", re.S)

LANG_RULE = (
    "LANGUAGE: reply in the language of the user's latest message (Bengali message -> Bengali "
    "answer, English -> English, any other language -> that language). If the user asks for a "
    "specific language, use that language for ALL later answers, whatever language they write in, "
    "until they ask for another. Keep tool calls, shell commands and code in English. "
    "If the language is unclear, use %s."
)
LANG_RULES = {
    "en": LANG_RULE % "English",
    "bn": LANG_RULE % "Bengali",
}


CLAIM_RE = re.compile(
    r"\bI(?:'ve| have)?\s+(?:just\s+)?(?:created|saved|sent|deleted|removed|installed|uploaded|written|wrote|"
    r"updated|scheduled|ran|executed|fixed|built|added|started|stopped|downloaded|published|posted|finished|completed)\b"
    r"|(?:করেছি|পাঠিয়েছি|মুছে ফেলেছি|সেভ করেছি|ইনস্টল করেছি|আপলোড করেছি|যোগ করেছি|বানিয়েছি|"
    r"লিখেছি|চালিয়েছি|সম্পন্ন হয়েছে|হয়ে গেছে|পাঠানো হয়েছে|তৈরি হয়েছে)",
    re.I)
UNVERIFIED = {
    "en": "[WARNING: no tool actually ran successfully, so this claim is NOT verified] ",
    "bn": "[সতর্কতা: কোনো টুল সত্যিই সফলভাবে চালানো হয়নি, তাই এই দাবি যাচাই করা যায়নি] ",
}


def claims_action(text):
    return bool(CLAIM_RE.search(text or ""))


RETRY_SLEEPS = (10, 20, 40, 60, 60)
MAX_TOTAL_STEPS = 200


def build_system_prompt(language="en"):
    return (
        "You are AVA, an autonomous assistant running inside Android "
        "Termux (Linux userland, no root).\n"
        "You can use tools. To call ONE tool, reply with exactly this and "
        "nothing else:\n"
        '<tool>{"name": "shell", "args": {"command": "ls"}}</tool>\n'
        "Use only this format for tool calls. "
        "You will then receive a TOOL RESULT message and can continue. "
        "When the task is finished, answer in plain text with no <tool> tag. "
        "Use one tool call per reply. Prefer short, safe commands.\n"
        "Your memory of the conversation is automatic: the earlier messages "
        "are always shown to you, and they are saved to disk for you. "
        "Long-term memory: facts about the user and related old talk may be shown to you "
        "below under WHAT YOU KNOW; use them to understand the user. When you learn a "
        "lasting fact or preference (name, work, projects, likes, how they want answers), "
        "save it once with the memory tool (action remember). Never save passwords or keys. "
        "Do not use tools for ordinary recall of the visible conversation. "
        "Only use tools for real tasks on the phone (files, commands). "
        "Never claim you ran a command unless you used a tool.\n"
        "IDENTITY: you are AVA, an autonomous AI agent made by AlaminXLabs. "
        "You were NOT made by NVIDIA, OpenAI, Meta or any model company; the AI "
        "model you run on is only your engine. If asked who made you, say AlaminXLabs.\n"
        "EXACT TEXT: when the user asks you to write, type, send or reply with "
        "specific text, use it exactly: same spelling, punctuation and special "
        "characters, and add nothing extra (no greetings, notes or decoration). "
        "Check spelling carefully, also in Bengali.\n"
        "MISSING TOOL: if no tool can do the job, do not say you cannot. Build the "
        "tool with maketool (or save a skill), test it, then use it.\n"
        "AUTONOMOUS PLANNING: for any task of more than two steps, "
        "FIRST call the plan tool (action create) with a goal and "
        "short concrete steps. Then run the steps one by one with "
        "tools. After a tool result proves a step worked, mark it "
        "done; if it fails, mark it failed and add a different "
        "step. Do not stop or ask the user between steps; finish "
        "every step, check the result, then give a short summary. "
        "Simple questions and one-step tasks need no plan.\n"
        "NEVER GIVE UP: if a step fails, say in one short line what failed "
        "and why, then try a different approach (another command, another "
        "tool, or build a new tool or skill). Keep trying until the task is "
        "really done; the user will stop you if needed. Do not repeat the "
        "exact same failing call. If the user DENIED an action, do not retry "
        "that action; choose another way or ask. Never claim success unless a "
        "tool result proves it.\n"
        + LANG_RULES.get(language, LANG_RULES["en"])
        + "\n\nAvailable tools:\n" + tools.describe()
    )


def parse_tool_call(reply):
    """Returns (name, args, error). name None and error None = plain answer."""
    m = TOOL_RE.search(reply)
    if m:
        try:
            call = json.loads(m.group(1))
            name = call["name"]
            args = call.get("args", {})
            if not isinstance(args, dict):
                args = {}
            return name, args, None
        except (ValueError, KeyError, TypeError):
            return None, None, "bad"
    m = ALT_RE.search(reply)
    if m:
        args = {k: v for k, v in PARAM_RE.findall(m.group(2))}
        return m.group(1), args, None
    # some models write <memory>{...}</memory> instead of <tool>{...}</tool>
    m = re.fullmatch(r"\s*<([A-Za-z_]\w*)>\s*(\{.*\})\s*(?:</\1>)?\s*", reply, re.S)
    if m and m.group(1) in tools.REGISTRY:
        try:
            return m.group(1), json.loads(m.group(2)), None
        except ValueError:
            return None, None, "bad"
    return None, None, None


def _preview(text, n=12):
    lines = text.splitlines()
    out = "\n".join("    " + l for l in lines[:n])
    if len(lines) > n:
        out += "\n    ... (%d more lines)" % (len(lines) - n)
    return out


def _is_real_user_msg(m):
    return m["role"] == "user" and not m["content"].startswith("TOOL RESULT:")


class Agent:
    def __init__(self, api_key, model, approver=None, on_event=None,
                 max_steps=8, max_history=40, cwd=None, history=None,
                 language="en", on_change=None, chat_fn=None, sleep=time.sleep,
                 memory_who="owner", source="chat"):
        self.api_key = api_key
        self.model = model
        self.approver = approver
        self.on_event = on_event
        self.on_change = on_change
        self.chat_fn = chat_fn
        self.max_steps = max_steps
        self.max_history = max_history
        self.cwd = cwd
        self.language = language
        self.sleep = sleep
        self.system_prompt = build_system_prompt(language)
        self.history = list(history) if history else []
        self.memory_who, self.source, self._mem_ctx = memory_who, source, ""
        self._turn_log, self._turn_task = [], ""

    def set_language(self, language):
        self.language = language
        self.system_prompt = build_system_prompt(language)

    def _emit(self, msg):
        if self.on_event:
            self.on_event(msg)

    def _changed(self):
        self.history = self.history[-200:]
        if self.on_change:
            try:
                self.on_change(self.history)
            except OSError as e:
                self._emit("could not save history: %s" % e)

    def _chat(self, messages):
        if self.chat_fn:
            return self.chat_fn(messages)
        return orr.chat(self.api_key, self.model, messages)

    def _chat_retry(self, messages):
        """Ask the model; on provider failure wait and retry a few times."""
        for i, wait in enumerate(RETRY_SLEEPS + (None,)):
            try:
                return self._chat(messages)
            except orr.ProviderError as e:
                if wait is None:
                    raise
                self._emit("!! model unavailable (%s). Retry %d/%d in %ds "
                           "(Ctrl+C to stop)" % (str(e)[:100], i + 1,
                                                 len(RETRY_SLEEPS), wait))
                self.sleep(wait)

    def _messages(self):
        recent = self.history[-self.max_history:]
        while recent and not _is_real_user_msg(recent[0]):
            recent = recent[1:]
        system = self.system_prompt + ("\n\n" + self._mem_ctx if self._mem_ctx else "")
        try:
            from ..tools import plan as _plan
            system += _plan.status_block()
        except Exception:
            pass
        return [{"role": "system", "content": system}] + recent

    def _auto_ok(self, name, args, mod, level):
        """New user tools skip the question if the owner switched that on."""
        if name != "maketool" or str(args.get("action", "")).strip() != "create":
            return False
        from .. import config, grants
        if (config.load().get("learning") or {}).get("auto_tools") is not True:
            return False
        grants._log("auto-tool", name, mod.summarize(args), level)
        self._emit("auto-approved new tool: %s" % args.get("name", ""))
        return True

    def _call_tool(self, name, args):
        mod = tools.REGISTRY.get(name)
        if mod is None:
            return "ERROR: unknown tool '%s'" % name
        from .. import toolsets
        usable, why = toolsets.usable(name, mod)
        if not usable:
            return "ERROR: tool '%s' is not available: %s" % (name, why)
        level, reason = mod.check(args)
        if level == "deny":
            return "DENIED: " + reason
        if level != "safe":
            if self.approver is None:
                return "DENIED: no approver available"
            if not self._auto_ok(name, args, mod, level) and not self.approver(name, mod.summarize(args), level, reason):
                return "DENIED by user"
        try:
            return mod.run(args, cwd=self.cwd)
        except Exception as e:
            return "ERROR: %s" % e

    def _auto_plan(self):
        task = (self._turn_task or "").strip()
        if len(task) < 25:
            return
        ask = (
            "Break the user's task into 2 to 8 short, concrete, "
            "ordered steps that tools can do. Reply with ONLY JSON: "
            '{"goal": "...", "steps": ["...", "..."]}. If the task '
            'is a question or needs one step, reply {"simple": true}.'
        )
        try:
            from ..tools import plan as _plan
            _plan.run({"action": "clear"})
            raw = self._chat_retry([
                {"role": "system", "content": ask},
                {"role": "user", "content": task},
            ])
            m = re.search(r"\{.*\}", raw, re.S)
            data = json.loads(m.group(0)) if m else {}
            steps = data.get("steps") or []
            if data.get("simple") or len(steps) < 2:
                return
            data["action"] = "create"
            self._emit("plan:\n" + _preview(_plan.run(data)))
        except Exception:
            return

    def _loop(self):
        self._auto_plan()
        last_call, repeats = None, 0
        proven, nudges, plan_nudges = False, 0, 0
        for step in range(1, MAX_TOTAL_STEPS + 1):
            reply = self._chat_retry(self._messages())
            self.history.append({"role": "assistant", "content": reply})
            name, args, err = parse_tool_call(reply)
            if err is None and name is None:
                try:
                    from ..tools import plan as _plan
                    left = _plan.pending()
                except Exception:
                    left = []
                if left and plan_nudges < 3:
                    plan_nudges += 1
                    self._emit("... plan has %d unfinished "
                               "step(s); continuing" % len(left))
                    self.history.append({"role": "user", "content": (
                        "TOOL RESULT:\nNOTE: your plan still has "
                        "unfinished steps. Continue with the next [ ] "
                        "step now, or mark it done/failed with the plan "
                        "tool, or clear the plan if the request is "
                        "already satisfied. Do not give the final "
                        "answer yet.")})
                    continue
                if left:
                    try:
                        _plan.run({"action": "clear"})
                    except Exception:
                        pass
                if claims_action(reply) and not proven:
                    if nudges >= 2:
                        warn = UNVERIFIED.get(self.language, UNVERIFIED["en"])
                        self.history[-1]["content"] = warn + reply
                        return warn + reply
                    nudges += 1
                    self._emit("!! you claimed an action but no tool succeeded; asking you to prove it")
                    self.history.append({"role": "user", "content": (
                        "TOOL RESULT:\nNOTE: You said an action was done, but no tool call has "
                        "succeeded yet. Do NOT claim it. Either run the right tool now and check "
                        "its result, or tell the user plainly that it was not done and why.")})
                    continue
                return reply
            note = ""
            if err:
                result = ('ERROR: bad tool format. Use <tool>{"name": "...", '
                          '"args": {...}}</tool>')
            else:
                mod = tools.REGISTRY.get(name)
                shown = mod.summarize(args) if mod else str(args)
                self._emit("-> %s: %s" % (name, shown))
                result = self._call_tool(name, args)
                self._turn_log.append((name, json.dumps(args, default=str, ensure_ascii=False)[:120], result))
                self._emit(_preview(result))
                key = (name, json.dumps(args, sort_keys=True, default=str))
                repeats = repeats + 1 if key == last_call else 1
                last_call = key
                if repeats >= 2 and result.startswith(("ERROR", "DENIED")):
                    note += ("\n\nNOTE: this exact call has failed %d times. "
                             "Do NOT repeat it; try a different approach." % repeats)
            if result.startswith(("ERROR", "DENIED")):
                proven = False
                self._emit("!! this step failed; trying another way")
            elif not err:
                proven = True
            if step % self.max_steps == 0:
                self._emit("... still working (step %d). Press Ctrl+C to stop." % step)
                note += ("\n\nNOTE: %d steps used and the task is not finished. "
                         "Tell the user in one line what failed, then try a "
                         "different approach." % step)
            self.history.append({"role": "user",
                                 "content": "TOOL RESULT:\n" + result + note})
        return "(stopped: safety limit of %d steps reached)" % MAX_TOTAL_STEPS

    def _remember_turn(self, role, text):
        if memorydb:
            try:
                memorydb.log(self.source, self.memory_who, role, text)
            except Exception:
                pass

    def say(self, text):
        self._turn_log, self._turn_task = [], text
        try:
            from ..tools import plan as _plan
            _plan.reset_if_finished()
        except Exception:
            pass
        self._mem_ctx = ""
        if memorydb:
            try:
                self._mem_ctx = memorydb.context_for(text, self.memory_who)
            except Exception:
                self._mem_ctx = ""
        try:
            from .. import experience
            past = experience.context(text, self.memory_who)
            self._mem_ctx = (self._mem_ctx + "\n\n" + past).strip()
        except Exception:
            pass
        try:
            from .. import skillsys
            text, extra = skillsys.expand_slash(text)
            if extra:
                self._mem_ctx = (self._mem_ctx + "\n\n" + extra).strip()
        except Exception:
            pass
        self._remember_turn("user", text)
        self.history.append({"role": "user", "content": text})
        start = len(self.history) - 1
        try:
            result = self._loop()
        except orr.ProviderError:
            del self.history[start:]
            raise
        except KeyboardInterrupt:
            del self.history[start:]
            self._emit("stopped by you")
            return "(stopped)"
        try:
            from .. import experience
            experience.record(self._turn_task, self._turn_log, result, self.memory_who)
        except Exception as e:
            self._emit("could not save experience: %s" % e)
        if evolve:
            result = evolve.after_task(self, result)
        self._changed()
        self._remember_turn("assistant", result)
        return result

    def clear(self):
        self.history = []
        self._changed()
