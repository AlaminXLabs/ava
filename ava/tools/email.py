"""Email access for AVA. Secrets are loaded locally and never returned."""
import email
import imaplib
import smtplib
import ssl
from email.header import decode_header
from email.message import EmailMessage
from email.utils import parseaddr

from .. import email_config

NAME = "email"
DESCRIPTION = (
    'Access the configured email account. '
    'args: {"action":"status"|"search"|"read"|"send", '
    '"query":"search text", "mail_id":"message number", '
    '"to":"recipient@example.com", "subject":"subject", "text":"body"}. '
    'status/search/read are read-only; send always requires owner approval. '
    'Never access passwords or change account security settings.'
)

def _s(args, key):
    return str(args.get(key, "")).strip()

def check(args):
    action = _s(args, "action").lower()
    if action in ("status", "search", "read"):
        return "safe", "read-only email operation"
    if action == "send":
        return "ask", "sends an email to an external recipient"
    return "deny", "unknown email action"

def summarize(args):
    action = _s(args, "action").lower()
    if action == "send":
        return "send email to %s; subject=%s" % (
            _s(args, "to"), _s(args, "subject")[:100])
    return "email " + action

def _settings():
    data = email_config.load()
    if not data.get("address") or not data.get("password"):
        raise ValueError("Email is not configured. Run: ava email setup")
    return data

def _decode(value):
    if not value:
        return ""
    parts = decode_header(value)
    result = []
    for part, charset in parts:
        if isinstance(part, bytes):
            try:
                result.append(part.decode(charset or "utf-8", errors="replace"))
            except LookupError:
                result.append(part.decode("utf-8", errors="replace"))
        else:
            result.append(part)
    return "".join(result)

def _connect(data):
    client = imaplib.IMAP4_SSL(
        data["imap_host"], int(data.get("imap_port", 993)),
        ssl_context=ssl.create_default_context(), timeout=20)
    client.login(data["address"], data["password"])
    return client

def _search(data, query):
    client = _connect(data)
    try:
        result, _ = client.select("INBOX", readonly=True)
        if result != "OK":
            raise ValueError("Could not open inbox")
        if query:
            # Search by sender, subject or body without interpreting raw IMAP syntax.
            safe = query.replace("\\", " ").replace('"', " ")[:120]
            criteria = '(OR FROM "%s" (OR SUBJECT "%s" BODY "%s"))' % (
                safe, safe, safe)
            result, rows = client.search(None, criteria)
        else:
            result, rows = client.search(None, "ALL")
        if result != "OK" or not rows:
            return client, []
        ids = rows[0].split()
        return client, ids[-20:][::-1]
    except Exception:
        try:
            client.logout()
        except Exception:
            pass
        raise

def _message(client, mail_id):
    result, rows = client.fetch(mail_id, "(BODY.PEEK[])")
    if result != "OK" or not rows or not rows[0]:
        return "ERROR: Could not read message"
    raw = rows[0][1]
    msg = email.message_from_bytes(raw)
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                payload = part.get_payload(decode=True)
                if payload:
                    body = payload.decode(
                        part.get_content_charset() or "utf-8", errors="replace")
                    break
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            body = payload.decode(
                msg.get_content_charset() or "utf-8", errors="replace")
    return (
        "From: %s\nTo: %s\nDate: %s\nSubject: %s\n\n%s"
        % (_decode(msg.get("From")), _decode(msg.get("To")),
           msg.get("Date", ""), _decode(msg.get("Subject")), body[:6000])
    )

def run(args, cwd=None):
    action = _s(args, "action").lower()
    try:
        data = _settings()
        if action == "status":
            return "Email configured: %s" % data["address"]
        if action in ("search", "read"):
            client, ids = _search(data, _s(args, "query") if action == "search" else "")
            try:
                if action == "search":
                    if not ids:
                        return "(no matching emails)"
                    return "\n".join(
                        "mail_id=%s" % i.decode("ascii", errors="ignore")
                        for i in ids)
                mail_id = _s(args, "mail_id")
                if not mail_id.isdigit():
                    return "ERROR: provide a numeric mail_id from search"
                if mail_id.encode() not in ids:
                    return "ERROR: mail_id not found in recent inbox results"
                return _message(client, mail_id.encode())
            finally:
                try:
                    client.logout()
                except Exception:
                    pass
        if action == "send":
            to = _s(args, "to")
            subject = _s(args, "subject")
            body = str(args.get("text", ""))
            recipient = parseaddr(to)[1]
            if not recipient or recipient != to or "\n" in to:
                return "ERROR: invalid recipient email address"
            if not subject or "\n" in subject or not body.strip():
                return "ERROR: subject and text are required"
            msg = EmailMessage()
            msg["From"] = data["address"]
            msg["To"] = recipient
            msg["Subject"] = subject
            msg.set_content(body)
            host = data["smtp_host"]
            port = int(data.get("smtp_port", 465))
            if port == 465:
                with smtplib.SMTP_SSL(
                    host, port, context=ssl.create_default_context(), timeout=20
                ) as server:
                    server.login(data["address"], data["password"])
                    server.send_message(msg)
            elif port == 587:
                with smtplib.SMTP(host, port, timeout=20) as server:
                    server.ehlo()
                    server.starttls(context=ssl.create_default_context())
                    server.ehlo()
                    server.login(data["address"], data["password"])
                    server.send_message(msg)
            else:
                return "ERROR: only SMTP ports 465 and 587 are supported"
            return "Email sent to %s" % recipient
        return "ERROR: unknown action"
    except Exception as exc:
        # Do not return exception text: providers may include sensitive details.
        return "ERROR: email operation failed (%s)" % type(exc).__name__
