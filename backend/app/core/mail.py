"""Sending emails (Stage 11d): the code for a login on a new device, and warnings.

The account is in backend/.env (MIT_MAIL_...). Without one, on a test computer, the email is written in the window
of the server, so everything can be tried. A real server does not start without one (config.problems).
"""
import logging
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from app.core.config import get_settings

log = logging.getLogger(__name__)
WAIT = 12  # seconds for the mail server to answer


class MailError(Exception):
    """The email could not be sent."""


def is_ready() -> bool:
    s = get_settings()
    return bool(s.mail_host and s.mail_from)


def send(to: str, subject: str, text: str, sender_name: str) -> None:
    s = get_settings()
    if not is_ready():
        if s.is_production:
            raise MailError("no email account in the settings")
        print(f"\n--- EMAIL (no email account yet, so it is only shown here) ---\nTo: {to}\n{subject}\n\n{text}\n---\n",
              file=sys.stderr, flush=True)
        return
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = formataddr((sender_name, s.mail_from)), to, subject
    m["Message-ID"] = make_msgid(domain=s.mail_from.rsplit("@", 1)[-1])
    m.set_content(text)
    try:
        if s.mail_port == 465:
            server = smtplib.SMTP_SSL(s.mail_host, s.mail_port, timeout=WAIT, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(s.mail_host, s.mail_port, timeout=WAIT)
        with server:
            if s.mail_port != 465:
                server.starttls(context=ssl.create_default_context())  # never the password without encryption
            if s.mail_user:
                server.login(s.mail_user, s.mail_password)
            server.send_message(m)
    except (OSError, smtplib.SMTPException, ValueError) as e:
        log.warning("An email could not be sent: %s", type(e).__name__)  # no address and no code in the log
        raise MailError(type(e).__name__) from None
