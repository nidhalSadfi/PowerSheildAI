"""SMTP mailer — sends incident reports (with PDF attachment) and alert emails.

Credentials come from settings (backend/.env). Alert emails are sent on a
background thread so the simulator tick is never blocked. Every send returns
(ok, detail) with a human-readable reason so the UI can show what happened.
"""
from __future__ import annotations

import smtplib
import threading
from email.message import EmailMessage

from app.config import get_settings


def _cfg():
    return get_settings()


def configured() -> bool:
    c = _cfg()
    return bool(c.mail_enabled and c.smtp_user and c.smtp_password)


def send_email(to: str, subject: str, body: str,
               attachment: tuple[str, bytes, str] | None = None) -> tuple[bool, str]:
    """attachment = (filename, data, mimesubtype e.g. 'pdf'). Returns (ok, detail)."""
    c = _cfg()
    if not c.mail_enabled:
        return False, "Email is disabled (POWERSHIELD_MAIL_ENABLED=false)."
    if not (c.smtp_user and c.smtp_password):
        return False, "SMTP credentials are not configured (backend/.env)."
    to = (to or c.alert_recipient or c.smtp_user).strip()
    if not to:
        return False, "No recipient specified."

    msg = EmailMessage()
    msg["From"] = c.mail_from or c.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    if attachment is not None:
        fname, data, subtype = attachment
        msg.add_attachment(data, maintype="application", subtype=subtype, filename=fname)

    try:
        with smtplib.SMTP(c.smtp_host, c.smtp_port, timeout=20) as s:
            s.ehlo()
            s.starttls()
            s.ehlo()
            s.login(c.smtp_user, c.smtp_password)
            s.send_message(msg)
        return True, f"Sent to {to}."
    except smtplib.SMTPAuthenticationError as e:
        return False, ("SMTP authentication failed — Gmail usually needs a 16-char "
                       "App Password, not the account password. (%s)" % _short(e))
    except Exception as e:  # noqa: BLE001 - surface any delivery error to the UI
        return False, f"{type(e).__name__}: {_short(e)}"


_alerts_paused = False   # circuit breaker: stop hammering SMTP after an auth failure


def send_alert_async(subject: str, body: str, to: str | None = None) -> None:
    """Fire-and-forget alert email (never blocks the caller / sim loop).

    After a single authentication failure alerts pause until the process
    restarts, so bad credentials can't spam the SMTP server on every incident.
    On-demand report emails are unaffected (they always attempt)."""
    c = _cfg()
    if _alerts_paused or not (c.alert_email_enabled and configured()):
        return
    recipient = to or c.alert_recipient or c.smtp_user

    def _run():
        global _alerts_paused
        ok, detail = send_email(recipient, subject, body)
        if not ok and "auth" in detail.lower():
            _alerts_paused = True

    threading.Thread(target=_run, daemon=True).start()


def _short(e) -> str:
    s = str(e)
    return (s[:180] + "…") if len(s) > 181 else s
