"""Lets the model use AVA's own features, so the owner can speak naturally."""
import os
import re

NAME = "control"
TOOLSET = "planning"
DESCRIPTION = ('Run one of AVA\'s own commands when the owner asks in ordinary words. args: {"command": "..."}. '
               "Commands: 'task: <job>' (a side helper does it in the background), 'কাজ তালিকা' (helpers and jobs), "
               "'cam list', 'cam snap NAME', 'cam look NAME what', 'cam on NAME', 'cam off NAME', 'গতি' (model "
               "speed), 'গতি বাড়াও', 'খোঁজ: <words>', 'মডেল ইনস্টল 7', 'ghlist', 'ghpush ACCOUNT REPO', "
               "'আপডেট আছে' , 'আপডেট করো' (install the newest update), 'আপডেট সবাইকে পাঠাও' (publish it for the others), 'cmd reminders daily HH:MM \"job\"', 'cmd reminders timer MINUTES \"text\"', 'restart'.")
SAFE = re.compile(r"^(?:(?:task|কাজ)\s*:|কাজ(?:ের)? তালিকা|cam (?:list|snap)\b|গতি$|গতি বাড়াও$|গতি স্বাভাবিক$|"
                  r"খোঁজ\s*:|ghlist$|cmd reminders\b|cmd smallmodels$|cmd wadelivery$|আপডেট আছে$)", re.I)
ASK = re.compile(r"^(?:cam (?:look|on|off)\b|মডেল ইনস্টল\b|ghpush\b|আপডেট করো$|আপডেট সবাইকে পাঠাও$|restart$)", re.I)


def check(args):
    command = str(args.get("command", "")).strip()
    if os.environ.get("AVA_TASK") and re.match(r"(?:task|কাজ)\s*:", command, re.I):
        return "deny", "a helper does its own job; it cannot make more jobs"
    if SAFE.match(command):
        return "safe", "one of AVA's own commands"
    if ASK.match(command):
        return "ask", "changes a setting or uploads: " + command[:80]
    return "deny", "not a command this tool runs"


def summarize(args):
    return str(args.get("command", ""))[:120]


def run(args, cwd=None):
    from .. import chatcmd, releasehook, speedhook, workhook
    command = str(args.get("command", "")).strip()
    try:
        for handle in (lambda c: releasehook.handle(c, confirmed=True), speedhook.handle, workhook.handle, chatcmd.handle):
            answer = handle(command)
            if answer is not None:
                return answer
    except Exception as error:
        return "ERROR: %s" % str(error)[:300]
    return "ERROR: unknown command"


# SOURCE_CONTROL
_check_before_source, _run_before_source = check, run


def check(args):
    command = str(args.get("command", "")).strip()
    if command in ("সোর্স আপলোড করো", "আপলোড তালিকা"):
        return "safe", "lists files; uploading still needs the owner's yes"
    if command == "গিট ঠিক করো":
        return "ask", "moves a stuck git folder to the backup folder"
    return _check_before_source(args)


def run(args, cwd=None):
    from .. import sourcehook
    answer = sourcehook.handle(str(args.get("command", "")).strip())
    return answer if answer is not None else _run_before_source(args, cwd)


DESCRIPTION += " Also: 'সোর্স আপলোড করো' (upload AVA's source), 'আপলোড তালিকা', 'গিট ঠিক করো'." 
