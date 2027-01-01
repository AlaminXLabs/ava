"""Official WhatsApp: send files and templates, show usage and health."""
import urllib.error

from .. import wacloudplus
from ..packbase import safe_path

NAME = "wa_official"
TOOLSET = "messaging"
DESCRIPTION = ('Official WhatsApp Cloud API. args: {"action": "send_file|template|templates|usage|health", '
               '"to": "number (empty = owner)", "path": "file", "caption": "", "name": "template name", '
               '"lang": "en_US"}. After 24 hours without a message from a person only a template can be sent.')


def check(args):
    action = str(args.get("action"))
    if action in ("usage", "health", "templates"):
        return "safe", "only reads"
    if action in ("send_file", "template"):
        return "ask", "sends through the official WhatsApp number"
    return "deny", "unknown action"


def summarize(args):
    return "%s to %s: %s" % (args.get("action"), args.get("to") or "owner",
                             args.get("path") or args.get("name") or "")


def run(args, cwd=None):
    from .. import wa_cloud
    action, data = str(args.get("action")), wa_cloud.load()
    try:
        if action == "usage":
            return wacloudplus.usage()
        if action == "health":
            return wacloudplus.health()
        if not data.get("token"):
            return "ERROR: official WhatsApp is not set up"
        if action == "templates":
            found = wa_cloud.graph(data["account"] + "/message_templates?limit=50", data["token"])
            return "\n".join("%s (%s) %s" % (t.get("name"), t.get("language"), t.get("status"))
                             for t in found.get("data", [])) or "no templates"
        to = "".join(c for c in str(args.get("to") or "") if c.isdigit()) or data["owner"]
        message = {"messaging_product": "whatsapp", "to": to}
        if action == "template":
            message.update(type="template", template={
                "name": str(args["name"]), "language": {"code": str(args.get("lang") or "en_US")}})
        elif action == "send_file":
            path = str(safe_path(args.get("path"), cwd))
            media_id, mime = wacloudplus.upload(path)
            kind = mime.split("/")[0]
            kind = kind if kind in ("image", "audio", "video") else "document"
            body = {"id": media_id}
            if kind != "audio" and args.get("caption"):
                body["caption"] = str(args["caption"])[:1000]
            if kind == "document":
                body["filename"] = path.rsplit("/", 1)[-1]
            message.update(type=kind, **{kind: body})
        else:
            return "ERROR: unknown action"
        wa_cloud.graph(data["id"] + "/messages", data["token"], message)
        return "sent to +" + to
    except urllib.error.HTTPError as error:
        return "ERROR: Meta HTTP %s: %s" % (error.code, error.read().decode("utf-8", "replace")[:300])
    except (OSError, ValueError, KeyError) as error:
        return "ERROR: %s" % error
