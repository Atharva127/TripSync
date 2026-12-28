import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings


def send_email(to: str, subject: str, body: str) -> None:
    """Send an email, or raise OSError. smtplib's own errors are OSErrors too."""
    if settings.email_backend == "console":
        # print, not the log: the body can hold a working invite link
        print(f"\n--- Email to {to}: {subject}\n{body}\n---\n", flush=True)
        return

    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    # Without a timeout, an unreachable server would block the worker thread forever
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        # Encrypt and check the certificate before sending the password
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)
