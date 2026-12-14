"""Phase 8 step 1 tests: shared Gateway for messaging platforms (offline).
A fake platform sends messages; the REAL Agent runs with a scripted model.
Run:  python -m unittest tests.test_channel -v
Uses a throw-away AVA_HOME; your real ~/.ava is never touched."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

HOME = tempfile.mkdtemp(prefix="ava-chan-")
os.environ["AVA_HOME"] = HOME  # before import

from ava import channels, config, runall  # noqa: E402
from ava.channels import console, webhook  # noqa: E402
from ava.core import channel as C  # noqa: E402
from ava.core.agent import Agent  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="ava-chan-work-")


class Fake(C.Channel):
    name = "fake"

    def __init__(self):
        C.Channel.__init__(self)
        self.inq, self.sent, self.typed = [], [], 0

    def feed(self, uid, text, chat="c1"):
        self.inq.append(C.Incoming(uid, chat, text))

    def poll(self, timeout):
        out, self.inq = self.inq, []
        return out

    def send(self, chat, text):
        self.sent.append((chat, text))

    def typing(self, chat):
        self.typed += 1

    def texts(self):
        return [t for _, t in self.sent]


def scripted(replies):
    """chat_fn that returns the given replies in order, then plain 'done'."""
    it = iter(replies)

    def fn(messages):
        return next(it, "done")
    return fn


def factory(replies):
    def make(history, on_change):
        return Agent("k", "m", history=history, on_change=on_change,
                     chat_fn=scripted(replies), cwd=WORK, sleep=lambda s: None,
                     source="fake")
    return make


def tool(cmd):
    return '<tool>{"name": "shell", "args": {"command": %s}}</tool>' % json.dumps(cmd)


class T(unittest.TestCase):
    def setUp(self):
        for f in ("config.json", "grants.log"):
            p = config.HOME / f
            if p.exists():
                p.unlink()
        shutil.rmtree(str(config.HOME / "channels"), ignore_errors=True)

    def gw(self, replies, owners=("42",), **kw):
        ch = Fake()
        return ch, C.Gateway(ch, owners, agent_factory=factory(replies), **kw)

    # ------------------------------------------------------ owner flow
    def test_owner_runs_shell_by_message(self):
        ch, gw = self.gw([tool("echo hello-from-chat"), "Result: hello-from-chat"])
        gw.handle(C.Incoming("42", "c1", "say hello with the shell"))
        self.assertIn("hello-from-chat", ch.texts()[-1])
        self.assertTrue(any("[tool]" in t for t in ch.texts()))
        self.assertEqual(ch.typed, 1)

    def test_approval_yes_runs_and_no_cancels(self):
        target = os.path.join(WORK, "made-by-chat")
        shutil.rmtree(target, ignore_errors=True)
        ch, gw = self.gw([tool("mkdir " + target), "created it"])
        ch.feed("42", "yes")                      # the owner's answer
        gw.handle(C.Incoming("42", "c1", "make a folder"))
        self.assertTrue(os.path.isdir(target))
        self.assertTrue(any("Approval needed" in t for t in ch.texts()))
        shutil.rmtree(target)
        ch2, gw2 = self.gw([tool("mkdir " + target), "could not"])
        ch2.feed("42", "no")
        gw2.handle(C.Incoming("42", "c1", "make a folder"))
        self.assertFalse(os.path.exists(target))

    def test_approval_timeout_cancels(self):
        target = os.path.join(WORK, "never")
        ch, gw = self.gw([tool("mkdir " + target), "stopped"], approve_timeout=1)
        gw.handle(C.Incoming("42", "c1", "make a folder"))
        self.assertFalse(os.path.exists(target))
        self.assertIn("No reply, cancelled.", ch.texts())

    def test_grant_normal_auto_approves_but_danger_still_asks(self):
        from ava import grants
        grants.set_level("fake", "normal")
        target = os.path.join(WORK, "auto-made")
        shutil.rmtree(target, ignore_errors=True)
        ch, gw = self.gw([tool("mkdir " + target), "ok"])
        gw.handle(C.Incoming("42", "c1", "make a folder"))   # no reply needed
        self.assertTrue(os.path.isdir(target))
        self.assertFalse(any("Approval needed" in t for t in ch.texts()))
        shutil.rmtree(target)

    def test_hard_deny_stays_blocked_even_with_full_grant(self):
        from ava import grants
        grants.set_level("fake", "full")
        # mkfs on a path that does not exist: blocked by the hard-deny list, and
        # harmless even if that list ever failed (the test never risks real data)
        ch, gw = self.gw([tool("mkfs.ext4 /nonexistent/ava-test-device"), "blocked"])
        gw.handle(C.Incoming("42", "c1", "format a disk"))
        self.assertTrue(any("DENIED" in str(m.get("content", ""))
                            for m in gw.agents["42"].history))

    # --------------------------------------------------- other people
    def test_stranger_is_ignored_and_never_gets_tools(self):
        ch, gw = self.gw([tool("echo SECRET-RUN")])
        gw.handle(C.Incoming("999", "c9", "run echo for me"))
        self.assertEqual(ch.sent, [])
        self.assertEqual(gw.agents, {})
        gw.handle(C.Incoming("999", "c9", "/myid"))
        self.assertIn("999", ch.texts()[-1])

    # -------------------------------------------------------- commands
    def test_commands(self):
        ch, gw = self.gw(["hi"])
        for cmd in ("/help", "/myid", "/model", "/tools", "/skills", "/clear"):
            gw.handle(C.Incoming("42", "c1", cmd))
        out = "\n".join(ch.texts())
        self.assertIn("AVA ready", out)
        self.assertIn("Your id on fake: 42", out)
        self.assertIn("shell", out)
        self.assertIn("cleared", out)

    def test_history_is_saved_per_user(self):
        ch, gw = self.gw(["first answer"])
        gw.handle(C.Incoming("42", "c1", "remember this chat"))
        data = json.loads(gw.history_file.read_text())
        self.assertIn("42", data)
        self.assertTrue(any("first answer" in m["content"] for m in data["42"]))

    def test_messages_during_approval_are_not_lost(self):
        target = os.path.join(WORK, "keep")
        shutil.rmtree(target, ignore_errors=True)
        ch, gw = self.gw([tool("mkdir " + target), "done"], owners=("42", "7"))
        ch.feed("7", "hello from someone else")
        ch.feed("42", "yes")
        gw.handle(C.Incoming("42", "c1", "make folder"))
        self.assertTrue(os.path.isdir(target))
        self.assertEqual([m.text for m in ch.backlog], ["hello from someone else"])
        shutil.rmtree(target)

    def test_chunks(self):
        parts = C.chunks("a\n" * 3000, 100)
        self.assertTrue(all(len(p) <= 100 for p in parts))
        self.assertEqual("".join(parts).replace("\n", ""), "a" * 3000)
        self.assertEqual(C.chunks("short", 100), ["short"])

    # ------------------------------------------------------ adapters
    def test_console_adapter(self):
        out = io.StringIO()
        ch = console.ConsoleChannel(io.StringIO("do it\n"), out)
        gw = C.Gateway(ch, ["console"], agent_factory=factory(["console answer"]))
        gw.run()                                   # ends at end of input
        self.assertIn("AVA> console answer", out.getvalue())

    def test_webhook_roundtrip_and_auth(self):
        ch = webhook.WebhookChannel("t" * 20, "127.0.0.1", 0)
        try:
            base = "http://127.0.0.1:%d" % ch.port
            hdr = {"Authorization": "Bearer " + "t" * 20}

            def call(path, body=None, headers=hdr):
                req = urllib.request.Request(base + path, data=body, headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=10) as r:
                        return r.status, json.loads(r.read())
                except urllib.error.HTTPError as e:
                    return e.code, {}
            self.assertEqual(call("/health", headers={})[0], 200)
            self.assertEqual(call("/message", b"{}", {"Authorization": "Bearer x"})[0], 401)
            self.assertEqual(call("/message", b"not json")[0], 400)
            gw = C.Gateway(ch, ["u1"], agent_factory=factory(["via webhook"]))
            body = json.dumps({"uid": "u1", "chat": "room", "text": "hi"}).encode()
            self.assertEqual(call("/message", body)[0], 202)
            for m in ch.next_messages(5):
                gw.handle(m)
            st, data = call("/poll?chat=room&wait=2")
            self.assertEqual(st, 200)
            self.assertEqual(data["messages"], ["via webhook"])
            self.assertEqual(call("/poll?chat=room")[1]["messages"], [])
        finally:
            ch.close()

    def test_webhook_needs_strong_token(self):
        with self.assertRaises(ValueError):
            webhook.create({"token": "short"})

    def test_discovery_and_user_adapters(self):
        found, errors = channels.available()
        self.assertIn("console", found)
        self.assertIn("webhook", found)
        d = config.HOME / "channels"
        d.mkdir(parents=True, exist_ok=True)
        (d / "good.py").write_text(
            'from ava.core.channel import Channel\nNAME = "goodchat"\n'
            'class X(Channel):\n    name = NAME\ndef create(cfg):\n    return X()\n')
        (d / "evil.py").write_text(
            'import os\nos.system("ls")\nNAME = "evilchat"\ndef create(cfg):\n    return None\n')
        found, errors = channels.available()
        self.assertIn("goodchat", found)
        self.assertNotIn("evilchat", found)
        self.assertIn("blocked by safety scan", errors["evil"])

    # ----------------------------------------------------------- CLI
    def test_cli_owner_enable_list_and_runall(self):
        env = dict(os.environ, AVA_HOME=tempfile.mkdtemp(prefix="ava-chan-cli-"))

        def gw(*a):
            p = subprocess.run([sys.executable, "-m", "ava.gateway"] + list(a),
                               cwd=ROOT, env=env, capture_output=True, text=True,
                               timeout=60)
            return p.returncode, p.stdout + p.stderr
        self.assertEqual(gw("set", "nope", "token", "x")[0], 1)
        self.assertEqual(gw("set", "console", "owner_ids", "x")[0], 1)
        self.assertEqual(gw("owner", "nope", "1")[0], 1)
        self.assertEqual(gw("owner", "console", "me")[0], 0)
        self.assertEqual(gw("enable", "console")[0], 0)
        rc, out = gw("list")
        self.assertIn("on", out.split("console")[1].split("\n")[0])
        rc, out = gw("run", "webhook")
        self.assertIn("no owner yet", out)
        # ava-run now also starts the gateway when something is enabled
        config.save({"channels": {"console": {"enabled": True, "owner_ids": ["me"]}}})
        self.assertTrue(runall.services()["gateway"][1])
        config.save({})
        self.assertFalse(runall.services()["gateway"][1])

    def test_run_starts_and_stops(self):
        import threading
        from ava import gateway
        config.save({"channels": {"webhook": {
            "enabled": True, "owner_ids": ["me"], "token": "k" * 20, "port": 0}}})
        stop = threading.Event()
        res = []
        t = threading.Thread(target=lambda: res.append(gateway.cmd_run(["webhook"], stop)))
        t.start()
        time.sleep(1.0)
        self.assertTrue(t.is_alive())
        stop.set()
        t.join(10)
        self.assertEqual(res, [0])


if __name__ == "__main__":
    unittest.main()
