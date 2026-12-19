"""notify.py -- e-mail sending (same SMTP setup and secrets as Portfolio-Manager)."""

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from .core import log

SMTP_HOST, SMTP_PORT = "smtp.agentmail.to", 465


def send_email(subject: str, html: str, cfg: dict) -> bool:
    a = cfg["alerts"]
    if not a.get("email_enabled"):
        log.info("  Email skipped (email_enabled is off)")
        return False
    missing = [env for env, key in (("EMAIL_FROM", "email_from"), ("EMAIL_PASSWORD", "email_password"),
                                    ("EMAIL_TO", "email_to")) if not a.get(key)]
    if missing:
        log.warning("  Email NOT sent - missing " + ", ".join(missing) +
                    " (GitHub Secret, or not passed to this workflow step)")
        return False
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = a["email_from"]
        msg["To"] = a["email_to"]
        msg.attach(MIMEText(html, "html"))
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=20) as s:
            s.login(a["email_from"], a["email_password"])
            s.send_message(msg)
        log.info("  Sent: " + subject)
        return True
    except Exception as e:            # never log the address or the password
        log.error(f"  Email failed: {type(e).__name__}")
        return False
