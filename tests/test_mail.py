import imaplib
import smtplib
from email.message import EmailMessage

import pytest

from venom.config import EmailConfig
from venom.tools.base import ToolRegistry
from venom.tools.mail import (
    HEADER_QUERY,
    MailAccount,
    _extract_body,
    _fold,
    _strip_html,
    _validate_recipients,
    build_email_tools,
)

HEADER_1 = (
    b"From: Alice <alice@example.com>\r\n"
    b"Subject: Facture de janvier\r\n"
    b"Date: Tue, 15 Dec 2026 10:00:00 +0100\r\n\r\n"
)
HEADER_2 = (
    b"From: Bob <bob@example.com>\r\n"
    b"Subject: Reunion equipe\r\n"
    b"Date: Mon, 14 Dec 2026 09:00:00 +0100\r\n\r\n"
)
MESSAGE_1 = HEADER_1 + b"Bonjour Carlos,\r\n\r\nVoici la facture.\r\n"


class FakeIMAP:
    def __init__(self, *_args, **_kwargs):
        self.selected = None

    def login(self, user, password):
        assert user == "me@example.com"
        assert password == "secret"
        return "OK", [b"logged in"]

    def select(self, mailbox, readonly=False):
        self.selected = (mailbox, readonly)
        return "OK", [b"1"]

    def uid(self, command, *args):
        if command == "search":
            return "OK", [b"1 2"]
        if command == "fetch":
            uid = args[0]
            if args[1] == HEADER_QUERY:
                return "OK", [(b"header", {"1": HEADER_1, "2": HEADER_2}[uid]), b")"]
            return "OK", [(b"body", {"1": MESSAGE_1, "2": MESSAGE_1}[uid]), b")"]
        raise AssertionError(f"commande inattendue : {command}")

    def logout(self):
        return "BYE", []


class FakeSMTP:
    def __init__(self, *_args, **_kwargs):
        self.message = None
        self.from_addr = None
        self.to_addrs = None
        self.started_tls = False

    def ehlo(self):
        return 250, b"ok"

    def starttls(self, context=None):
        self.started_tls = True
        return 220, b"ready"

    def login(self, user, password):
        assert user == "me@example.com"
        assert password == "secret"
        return 235, b"authenticated"

    def send_message(self, message, from_addr=None, to_addrs=None):
        self.message = message
        self.from_addr = from_addr
        self.to_addrs = to_addrs

    def quit(self):
        return 221, b"bye"


@pytest.fixture
def mail_config(monkeypatch):
    monkeypatch.setenv("VENOM_EMAIL_PASSWORD", "secret")
    return EmailConfig(
        address="me@example.com",
        imap_host="imap.example.com",
        smtp_host="smtp.example.com",
    )


def test_fold_and_html_helpers():
    assert _fold("Résumé d'été") == "resume d'ete"
    assert _strip_html("<p>Bonjour <b>Carlos</b></p><script>x()</script>") == "Bonjour Carlos"


def test_recipient_validation():
    assert _validate_recipients("Carlos <carlos@example.com>", "b@example.com") == [
        "carlos@example.com",
        "b@example.com",
    ]
    with pytest.raises(ValueError):
        _validate_recipients("pas-une-adresse")
    with pytest.raises(ValueError):
        _validate_recipients("a@example.com\nBcc: pirate@example.com")


def test_extract_body_prefers_plain_text():
    message = EmailMessage()
    message.set_content("Bonjour Carlos")
    assert _extract_body(message, 100) == "Bonjour Carlos"


def test_extract_body_falls_back_to_html():
    message = EmailMessage()
    message.set_content("<p>Bonjour <b>Carlos</b></p>", subtype="html")
    assert _extract_body(message, 100) == "Bonjour Carlos"


def test_inbox_filters_and_formats(monkeypatch, mail_config):
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeIMAP)
    account = MailAccount(mail_config)

    result = account.inbox(limit=5, query="facture")
    assert "[uid 1]" in result
    assert "Facture de janvier" in result
    assert "Reunion equipe" not in result
    assert "email_read" in result


def test_inbox_reads_headers_and_body(monkeypatch, mail_config):
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeIMAP)
    account = MailAccount(mail_config)

    result = account.read("1")
    assert "Objet : Facture de janvier" in result
    assert "Bonjour Carlos" in result


def test_send_uses_smtp_and_validates_recipients(monkeypatch, mail_config):
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    account = MailAccount(mail_config)

    result = account.send(
        "Carlos <carlos@example.com>",
        "Test",
        "Bonjour",
    )
    assert "1 destinataire" in result


def test_build_email_tools_registers_send_with_confirmation(mail_config):
    tools = build_email_tools(mail_config)
    names = {tool.name for tool in tools}
    assert {"email_inbox", "email_read", "email_send"} <= names
    send = next(tool for tool in tools if tool.name == "email_send")
    assert send.requires_confirmation is True


def test_email_send_is_cancelled_without_confirmation(mail_config):
    registry = ToolRegistry()
    for tool in build_email_tools(mail_config):
        registry.register(tool)
    result = registry.execute(
        "email_send",
        {"to": "carlos@example.com", "subject": "Test", "body": "Bonjour"},
        confirm=lambda _question: False,
    )
    assert "Action annulée" in result


def test_send_requires_password_env(monkeypatch, mail_config):
    monkeypatch.delenv("VENOM_EMAIL_PASSWORD", raising=False)
    account = MailAccount(mail_config)
    with pytest.raises(RuntimeError, match="VENOM_EMAIL_PASSWORD"):
        account.send("carlos@example.com", "Test", "Bonjour")


def test_build_email_tools_imap_only_has_no_send():
    tools = build_email_tools(
        EmailConfig(address="me@example.com", imap_host="imap.example.com")
    )
    names = {tool.name for tool in tools}
    assert names == {"email_inbox", "email_read"}


def test_build_email_tools_smtp_only_has_only_send():
    tools = build_email_tools(
        EmailConfig(address="me@example.com", smtp_host="smtp.example.com")
    )
    assert [tool.name for tool in tools] == ["email_send"]
