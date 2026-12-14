"""Outils e-mail IMAP/SMTP, sans dépendance externe."""

from __future__ import annotations

import html
import imaplib
import os
import re
import smtplib
import ssl
import unicodedata
from datetime import UTC
from email import policy
from email.message import EmailMessage, Message
from email.parser import BytesParser
from email.utils import formatdate, getaddresses, make_msgid, parsedate_to_datetime

from venom.config import EmailConfig
from venom.tools.base import Tool

HEADER_QUERY = "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])"


def _fold(text: str) -> str:
    """Minuscules sans accents, pour une recherche tolérante."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _clean(value: object, limit: int = 200) -> str:
    text = " ".join(str(value or "").split())
    return text[:limit]


def _format_date(raw: str) -> str:
    raw = str(raw or "").strip()
    if not raw:
        return "(date inconnue)"
    try:
        parsed = parsedate_to_datetime(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone().strftime("%d/%m %H:%M")
    except (TypeError, ValueError, OverflowError):
        return _clean(raw, 40)


def _strip_html(content: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", content)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return " ".join(html.unescape(text).split())


def _extract_body(message: Message, max_chars: int) -> str:
    plain: list[str] = []
    html_parts: list[str] = []
    for part in message.walk():
        if part.is_multipart() or part.get_content_disposition() == "attachment":
            continue
        content_type = part.get_content_type()
        if content_type not in {"text/plain", "text/html"}:
            continue
        try:
            payload = part.get_payload(decode=True)
        except (TypeError, ValueError):
            continue
        if not payload:
            continue
        charset = part.get_content_charset() or "utf-8"
        try:
            decoded = payload.decode(charset, errors="replace")
        except LookupError:
            decoded = payload.decode("utf-8", errors="replace")
        if content_type == "text/plain":
            plain.append(decoded)
        else:
            html_parts.append(decoded)

    if plain:
        body = "\n".join(plain)
    elif html_parts:
        body = _strip_html("\n".join(html_parts))
    else:
        body = ""
    body = body.strip()
    if len(body) > max_chars:
        body = body[:max_chars] + "\n… [message tronqué]"
    return body or "(corps vide ou non textuel)"


def _validate_header(value: str, name: str) -> str:
    value = value.strip()
    if "\r" in value or "\n" in value:
        raise ValueError(f"{name} invalide : retour à la ligne interdit.")
    return value


def _validate_recipients(*values: str) -> list[str]:
    raw = ", ".join(value for value in values if value and value.strip())
    if "\r" in raw or "\n" in raw:
        raise ValueError("Destinataire invalide : retour à la ligne interdit.")
    addresses: list[str] = []
    for _name, address in getaddresses([raw]):
        address = address.strip()
        if not address:
            continue
        if "@" not in address or any(char.isspace() for char in address):
            raise ValueError(f"Adresse e-mail invalide : {address}")
        addresses.append(address)
    if not addresses:
        raise ValueError("Aucun destinataire valide.")
    return addresses


def _first_payload(parts: list[object]) -> bytes | None:
    for item in parts:
        if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
            return item[1]
    return None


class MailAccount:
    def __init__(self, cfg: EmailConfig) -> None:
        self.cfg = cfg

    @property
    def user(self) -> str:
        return self.cfg.username.strip() or self.cfg.address.strip()

    def _password(self) -> str:
        password = os.environ.get(self.cfg.password_env, "").strip()
        if not password:
            raise RuntimeError(
                "Mot de passe e-mail manquant : exporte "
                f"`{self.cfg.password_env}` dans l'environnement ou `.env`."
            )
        return password

    def _imap(self) -> imaplib.IMAP4:
        if not self.cfg.imap_host:
            raise RuntimeError("Aucun serveur IMAP configuré.")
        password = self._password()
        if self.cfg.imap_ssl:
            client: imaplib.IMAP4 = imaplib.IMAP4_SSL(
                self.cfg.imap_host,
                self.cfg.imap_port,
                timeout=self.cfg.timeout_s,
            )
        else:
            client = imaplib.IMAP4(
                self.cfg.imap_host,
                self.cfg.imap_port,
                timeout=self.cfg.timeout_s,
            )
            if self.cfg.imap_starttls:
                client.starttls(ssl_context=ssl.create_default_context())
        client.login(self.user, password)
        return client

    def _smtp(self) -> smtplib.SMTP:
        if not self.cfg.smtp_host:
            raise RuntimeError("Aucun serveur SMTP configuré.")
        password = self._password()
        if self.cfg.smtp_ssl:
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                self.cfg.smtp_host,
                self.cfg.smtp_port,
                timeout=self.cfg.timeout_s,
                context=ssl.create_default_context(),
            )
        else:
            client = smtplib.SMTP(
                self.cfg.smtp_host,
                self.cfg.smtp_port,
                timeout=self.cfg.timeout_s,
            )
            client.ehlo()
            if self.cfg.smtp_starttls:
                client.starttls(context=ssl.create_default_context())
                client.ehlo()
        client.login(self.user, password)
        return client

    def inbox(self, limit: int = 5, unread_only: bool = False, query: str = "") -> str:
        limit = max(1, min(int(limit), 20))
        query_folded = _fold(query.strip())
        client = self._imap()
        try:
            status, _ = client.select(self.cfg.mailbox, readonly=True)
            if status != "OK":
                return f"Impossible d'ouvrir la boîte `{self.cfg.mailbox}`."
            criteria = ("UNSEEN",) if unread_only else ("ALL",)
            status, data = client.uid("search", None, *criteria)
            if status != "OK":
                return "Recherche IMAP refusée par le serveur."
            raw_ids = data[0].split() if data and data[0] else []
            uids = [uid.decode("ascii", errors="ignore") for uid in reversed(raw_ids)]
            uids = [uid for uid in uids if uid.isdigit()]
            if not uids:
                return "Aucun message."

            # Pour une recherche textuelle, on inspecte un peu plus que la limite
            # demandée afin de filtrer sur l'expéditeur et l'objet.
            scan = uids[: min(len(uids), 50 if query_folded else limit)]
            lines: list[str] = []
            for uid in scan:
                status, parts = client.uid("fetch", uid, HEADER_QUERY)
                if status != "OK":
                    continue
                raw = _first_payload(parts)
                if raw is None:
                    continue
                message = BytesParser(policy=policy.default).parsebytes(raw)
                sender = _clean(message.get("From", "(expéditeur inconnu)"), 140)
                subject = _clean(message.get("Subject", "(sans objet)"), 180)
                if query_folded and query_folded not in _fold(f"{sender} {subject}"):
                    continue
                date = _format_date(str(message.get("Date", "")))
                lines.append(f"[uid {uid}] {date} — {sender} — {subject}")
                if len(lines) >= limit:
                    break

            if not lines:
                suffix = " correspondant à la recherche" if query_folded else ""
                return f"Aucun message{suffix}."
            result = f"Boîte {self.cfg.mailbox} — {len(lines)} message(s) :\n" + "\n".join(lines)
            return result + "\n\nUtilise `email_read(uid)` pour lire le corps d'un message."
        finally:
            try:
                client.logout()
            except (imaplib.IMAP4.error, OSError):
                pass

    def read(self, uid: str, max_chars: int = 4000) -> str:
        uid = uid.strip()
        if not uid.isdigit():
            return "UID invalide : utilise un uid affiché par `email_inbox`."
        max_chars = max(500, min(int(max_chars), 8000))
        client = self._imap()
        try:
            status, _ = client.select(self.cfg.mailbox, readonly=True)
            if status != "OK":
                return f"Impossible d'ouvrir la boîte `{self.cfg.mailbox}`."
            status, parts = client.uid("fetch", uid, "(BODY.PEEK[])")
            if status != "OK":
                return f"Message {uid} introuvable."
            raw = _first_payload(parts)
            if raw is None:
                return f"Message {uid} introuvable."
            message = BytesParser(policy=policy.default).parsebytes(raw)
            headers = [
                f"De : {_clean(message.get('From', '(inconnu)'), 200)}",
                f"À : {_clean(message.get('To', '(inconnu)'), 200)}",
                f"Date : {_format_date(str(message.get('Date', '')))}",
                f"Objet : {_clean(message.get('Subject', '(sans objet)'), 240)}",
            ]
            body = _extract_body(message, max_chars)
            return "\n".join(headers) + "\n\n" + body
        finally:
            try:
                client.logout()
            except (imaplib.IMAP4.error, OSError):
                pass

    def send(self, to: str, subject: str, body: str, cc: str = "") -> str:
        to = _validate_header(to, "Destinataire")
        cc = _validate_header(cc, "Copie") if cc else ""
        subject = _validate_header(subject, "Objet") or "(sans objet)"
        recipients = _validate_recipients(to, cc)
        if not self.cfg.address:
            raise RuntimeError("Renseigne `tools.email.address` avant d'envoyer un message.")

        message = EmailMessage()
        message["From"] = self.cfg.address
        message["To"] = to
        if cc:
            message["Cc"] = cc
        message["Subject"] = subject
        message["Date"] = formatdate(localtime=True)
        domain = self.cfg.address.rsplit("@", 1)[-1] if "@" in self.cfg.address else None
        message["Message-ID"] = make_msgid(domain=domain)
        message.set_content(body.strip() or "(message vide)")

        client = self._smtp()
        try:
            client.send_message(
                message,
                from_addr=self.cfg.address,
                to_addrs=recipients,
            )
        finally:
            try:
                client.quit()
            except (smtplib.SMTPException, OSError):
                pass
        return f"Message envoyé à {len(recipients)} destinataire(s)."


def build_email_tools(cfg: EmailConfig) -> list[Tool]:
    account = MailAccount(cfg)
    tools: list[Tool] = []

    if cfg.imap_host:
        def email_inbox(limit: int = 5, unread_only: bool = False, query: str = "") -> str:
            return account.inbox(limit=limit, unread_only=unread_only, query=query)

        def email_read(uid: str, max_chars: int = 4000) -> str:
            return account.read(uid=uid, max_chars=max_chars)

        tools.extend(
            [
                Tool(
                    name="email_inbox",
                    description=(
                        "Liste les derniers e-mails (expéditeur, objet, date, uid). "
                        "Filtre possible sur l'expéditeur ou l'objet. "
                        "Utilise `email_read` pour le corps."
                    ),
                    parameters={
                        "type": "object",
                        "properties": {
                            "limit": {"type": "integer", "default": 5},
                            "unread_only": {"type": "boolean", "default": False},
                            "query": {"type": "string", "default": ""},
                        },
                    },
                    func=email_inbox,
                ),
                Tool(
                    name="email_read",
                    description="Lit le corps d'un e-mail à partir de son uid.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "uid": {"type": "string"},
                            "max_chars": {"type": "integer", "default": 4000},
                        },
                        "required": ["uid"],
                    },
                    func=email_read,
                ),
            ]
        )

    if cfg.smtp_host:
        def email_send(to: str, subject: str, body: str, cc: str = "") -> str:
            return account.send(to=to, subject=subject, body=body, cc=cc)

        tools.append(
            Tool(
                name="email_send",
                description=(
                    "Envoie un e-mail depuis l'adresse configurée. "
                    "Confirmation obligatoire ; pas de pièces jointes."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "to": {"type": "string"},
                        "subject": {"type": "string"},
                        "body": {"type": "string"},
                        "cc": {"type": "string", "default": ""},
                    },
                    "required": ["to", "subject", "body"],
                },
                func=email_send,
                requires_confirmation=True,
            )
        )

    return tools
