"""Secure email account configuration for AVA."""
import getpass
import json
import os
import imaplib
import smtplib
import ssl
from pathlib import Path

from . import config

EMAIL_FILE = config.HOME / "email.json"

PROVIDERS = {
    "gmail": {
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 465,
    },
    "outlook": {
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
        "smtp_host": "smtp.office365.com",
        "smtp_port": 587,
    },
    "yahoo": {
        "imap_host": "imap.mail.yahoo.com",
        "imap_port": 993,
        "smtp_host": "smtp.mail.yahoo.com",
        "smtp_port": 465,
    },
}

def load():
    try:
        data = json.loads(EMAIL_FILE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}

def save(data):
    config.HOME.mkdir(parents=True, exist_ok=True)
    os.chmod(config.HOME, 0o700)
    tmp = EMAIL_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    os.chmod(tmp, 0o600)
    tmp.replace(EMAIL_FILE)
    os.chmod(EMAIL_FILE, 0o600)

def setup():
    print("== AVA Email Setup ==")
    print("Choose provider:")
    names = list(PROVIDERS)
    for i, name in enumerate(names, 1):
        print("%d) %s" % (i, name.title()))
    print("4) Custom IMAP/SMTP")

    choice = input("Choose 1-4: ").strip()
    if choice in ("1", "2", "3"):
        provider = names[int(choice) - 1]
        settings = dict(PROVIDERS[provider])
    elif choice == "4":
        provider = "custom"
        settings = {}
        settings["imap_host"] = input("IMAP server: ").strip()
        settings["imap_port"] = 993
        settings["smtp_host"] = input("SMTP server: ").strip()
        try:
            settings["smtp_port"] = int(input("SMTP port (465 or 587): ").strip())
        except ValueError:
            print("Invalid SMTP port.")
            return 1
    else:
        print("Invalid choice.")
        return 1

    address = input("Email address: ").strip()
    if not address or "@" not in address or any(c.isspace() for c in address):
        print("Invalid email address.")
        return 1

    password = getpass.getpass("App Password (hidden): ").strip()
    if not password:
        print("No password entered.")
        return 1

    settings.update({
        "provider": provider,
        "address": address,
        "password": password,
    })
    save(settings)
    print("Email settings saved securely:", EMAIL_FILE)
    print("File permissions: 600")
    print("Run 'ava email test' after the email test command is installed.")
    return 0

def status():
    data = load()
    if not data:
        print("Email: NOT CONFIGURED")
        return 1
    print("Email: CONFIGURED")
    print("Address:", data.get("address", ""))
    print("Provider:", data.get("provider", "custom"))
    print("Password: hidden")
    return 0

def test_connection():
    data = load()
    if not data.get("address") or not data.get("password"):
        print("Email: NOT CONFIGURED")
        return 1

    password = data["password"]
    if data.get("provider") == "gmail":
        password = password.replace(" ", "")

    try:
        client = imaplib.IMAP4_SSL(
            data["imap_host"], int(data.get("imap_port", 993)),
            ssl_context=ssl.create_default_context(), timeout=20)
        client.login(data["address"], password)
        client.logout()
        print("IMAP login: SUCCESS")
    except Exception as exc:
        print("IMAP login: FAILED (%s)" % type(exc).__name__)
        return 1

    try:
        host = data["smtp_host"]
        port = int(data.get("smtp_port", 465))
        if port == 465:
            with smtplib.SMTP_SSL(
                host, port, context=ssl.create_default_context(), timeout=20
            ) as server:
                server.login(data["address"], password)
        elif port == 587:
            with smtplib.SMTP(host, port, timeout=20) as server:
                server.ehlo()
                server.starttls(context=ssl.create_default_context())
                server.ehlo()
                server.login(data["address"], password)
        else:
            print("SMTP test: unsupported port")
            return 1
        print("SMTP login: SUCCESS")
    except Exception as exc:
        print("SMTP login: FAILED (%s)" % type(exc).__name__)
        return 1

    print("Email connection test: SUCCESS. No email was sent.")
    return 0

def remove():
    try:
        EMAIL_FILE.unlink()
        print("Email configuration removed.")
    except FileNotFoundError:
        print("Email configuration was not set.")
    return 0
