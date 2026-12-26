"""Outgoing email over SMTP."""
import smtplib
import ssl
from email.message import EmailMessage

from config import settings
from utils.http import ApiError


def send(to, subject, body, attachment=None, reply_to=None):
    if not settings.EMAIL_ENABLED:
        raise ApiError('Email is not set up on this server.', 503)
    msg = EmailMessage()
    msg['From'], msg['To'] = settings.SMTP_FROM, to
    msg['Subject'] = ' '.join(subject.split())
    if reply_to:
        msg['Reply-To'] = reply_to
    msg.set_content(body)
    if attachment:
        name, data = attachment
        msg.add_attachment(data, maintype='application', subtype='pdf', filename=name)
    context = ssl.create_default_context()
    if settings.SMTP_PORT == 465:
        server = smtplib.SMTP_SSL(settings.SMTP_HOST, 465, timeout=15, context=context)
    else:
        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15)
    with server:
        if settings.SMTP_PORT != 465 and settings.SMTP_HOST not in ('localhost', '127.0.0.1'):
            server.starttls(context=context)
        if settings.SMTP_USER:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)
