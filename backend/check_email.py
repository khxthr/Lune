"""Sends one test email to yourself. Run: .venv/bin/python check_email.py"""
import smtplib

from config import settings
from utils import mailer

if not settings.EMAIL_ENABLED:
    raise SystemExit('Email is off. Fill in SMTP_USER and SMTP_PASSWORD in backend/.env and save the file.')
try:
    mailer.send(settings.SMTP_FROM, 'Lune email test', 'Email works. Password resets and invoice emails are now switched on.')
except smtplib.SMTPAuthenticationError:
    raise SystemExit('The mail server refused the login. Check the address, and use an app password, '
                     'not your normal password.')
except (OSError, smtplib.SMTPException) as e:
    raise SystemExit(f'Could not send: {e}')
print(f'Sent to {settings.SMTP_FROM}. Check your inbox and spam folder, then restart Lune.')
