"""Sending email behind a small, swappable interface (DESIGN.md §11, D-4).

Modules build an `OutgoingEmail` and hand it to `send_in_background`. Which
sender is used comes from settings:

- `smtp`: any SMTP server. Gmail is used for testing only; the production
  provider is still open (D-4), and most providers accept SMTP, so changing
  provider is a settings change.
- `console`: prints the email to the log. Allowed in `local` and `ci` only,
  because the email contains a live link.

Tests replace the sender through FastAPI's dependency overrides. Never log
email bodies outside the console sender: they contain one-time tokens.
"""

import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings, get_settings

logger = logging.getLogger("app.email")

# Port 465 speaks TLS from the start; every other port must upgrade with STARTTLS.
_IMPLICIT_TLS_PORT = 465


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    text: str
    # A short label for logs (e.g. "PASSWORD_RESET"); never the address or body.
    kind: str


class EmailSender(Protocol):
    def send(self, email: OutgoingEmail) -> None: ...


class EmailNotConfiguredError(RuntimeError):
    pass


class SmtpEmailSender:
    def __init__(self, settings: Settings) -> None:
        missing = [
            name
            for name, value in (
                ("SMTP_HOST", settings.smtp_host),
                ("EMAIL_FROM", settings.email_from),
            )
            if not value
        ]
        if missing:
            raise EmailNotConfiguredError(f"Set {', '.join(missing)} to send email over SMTP.")
        self._settings = settings

    def send(self, email: OutgoingEmail) -> None:
        s = self._settings
        message = EmailMessage()
        message["From"] = s.email_from
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.text)

        context = ssl.create_default_context()
        if s.smtp_port == _IMPLICIT_TLS_PORT:
            with smtplib.SMTP_SSL(
                s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds, context=context
            ) as smtp:
                self._login_and_send(smtp, message)
        else:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds) as smtp:
                smtp.starttls(context=context)  # refuses to continue without TLS
                self._login_and_send(smtp, message)

    def _login_and_send(self, smtp: smtplib.SMTP, message: EmailMessage) -> None:
        if self._settings.smtp_username:
            smtp.login(self._settings.smtp_username, self._settings.smtp_password)
        smtp.send_message(message)


class ConsoleEmailSender:
    """Development only: prints the email, link included, to the log."""

    def __init__(self, settings: Settings) -> None:
        if not settings.console_email_allowed:
            raise EmailNotConfiguredError(
                "EMAIL_BACKEND=console is only allowed in local and CI; configure SMTP."
            )

    def send(self, email: OutgoingEmail) -> None:
        logger.warning(
            "Console email (not sent)\nTo: %s\nSubject: %s\n\n%s",
            email.to,
            email.subject,
            email.text,
        )


class _UnavailableEmailSender:
    """Used when email is misconfigured: every send fails and is logged by
    `deliver`, but the request that triggered it (e.g. registration) still works."""

    def __init__(self, problem: str) -> None:
        self._problem = problem

    def send(self, email: OutgoingEmail) -> None:
        raise EmailNotConfiguredError(self._problem)


def get_email_sender() -> EmailSender:
    """FastAPI dependency: the configured sender. Tests override it."""
    settings = get_settings()
    try:
        if settings.email_backend == "smtp":
            return SmtpEmailSender(settings)
        return ConsoleEmailSender(settings)
    except EmailNotConfiguredError as exc:
        return _UnavailableEmailSender(str(exc))


def deliver(sender: EmailSender, email: OutgoingEmail) -> None:
    """Send one email, logging (not raising) a failure.

    Runs after the response has been sent, so a failure cannot reach the
    user; they can ask for a new email. The log names the kind only.
    """
    try:
        sender.send(email)
    except Exception:
        logger.exception("Sending a %s email failed", email.kind)
