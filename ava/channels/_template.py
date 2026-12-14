"""TEMPLATE for a new messaging platform. Copy this file, remove the leading
underscore from the name, fill in the two methods. Put your copy in
~/.ava/channels/ (yours) or in ava/channels/ (built in).

Then:  python -m ava.gateway owner myplatform <your id on that platform>
       python -m ava.gateway enable myplatform
       python -m ava.gateway run
Ask the platform's bot to send  /myid  to learn your id.
Shell commands, files, web, tools, skills and memory all work from chat with
no further code; approvals are asked in the same chat.
"""
import json
import urllib.request

from ava.core.channel import Channel, Incoming

NAME = "myplatform"
DESCRIPTION = "what this platform is"


class MyChannel(Channel):
    name = NAME

    def __init__(self, token):
        Channel.__init__(self)
        self.token = token
        self.offset = 0

    def poll(self, timeout):
        # Ask the platform for new messages (long-poll up to `timeout` seconds).
        # Return [Incoming(uid, chat, text, name), ...]; return [] if none.
        return []

    def send(self, chat, text):
        # Deliver `text` to the platform chat `chat`.
        pass


def create(cfg):
    return MyChannel(cfg.get("token", ""))
