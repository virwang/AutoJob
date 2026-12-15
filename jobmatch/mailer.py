"""Send mail through the SMTP server named in the app settings. TLS only."""
import smtplib
import ssl
from email.message import EmailMessage

MAX_ATTACHED = 15 * 1024 * 1024  # most mail services refuse messages over about 20-25 MB once encoded


def configured(config):
    return all(config.get(k) for k in ("SMTP_HOST", "MAIL_FROM", "SITE_URL"))


def send(config, to, subject, body, attachments=()):
    message = EmailMessage()
    message["From"], message["To"] = config["MAIL_FROM"], to
    message["Subject"] = " ".join(subject.split())[:200]  # job text must not add mail headers
    message.set_content(body)
    for name, data in attachments:
        message.add_attachment(data, maintype="application", subtype="pdf", filename=name)
    port, context = int(config.get("SMTP_PORT") or 587), ssl.create_default_context()
    if port == 465:
        server = smtplib.SMTP_SSL(config["SMTP_HOST"], port, timeout=20, context=context)
    else:
        server = smtplib.SMTP(config["SMTP_HOST"], port, timeout=20)
    with server:
        if port != 465:
            server.starttls(context=context)
        if config.get("SMTP_USER"):
            server.login(config["SMTP_USER"], config.get("SMTP_PASSWORD", ""))
        server.send_message(message)
