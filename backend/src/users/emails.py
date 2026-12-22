"""Transactional email for sign-in codes."""

from __future__ import annotations

from django.conf import settings
from django.core.mail import send_mail

from users.models import EmailCode

_COPY = {
    EmailCode.Purpose.SIGN_IN: (
        "{code} is your Birr AI sign-in code",
        "Enter this code to sign in to Birr AI. If you don't have an account "
        "yet, this creates one.",
    ),
    EmailCode.Purpose.RESET: (
        "{code} is your Birr AI password reset code",
        "Enter this code to choose a new password for your Birr AI account.",
    ),
    EmailCode.Purpose.CHANGE_EMAIL: (
        "{code} confirms your new Birr AI email",
        "Enter this code to make this address your Birr AI sign-in email.",
    ),
}

_FOOTER = (
    "The code expires in 10 minutes. If you didn't ask for it, ignore this "
    "email: nothing changes without the code."
)


def send_code_email(email: str, code: str, purpose: EmailCode.Purpose) -> None:
    subject, intro = _COPY[purpose]
    subject = subject.format(code=code)
    text = f"{intro}\n\n    {code}\n\n{_FOOTER}\n\nBirr AI · {settings.SITE_URL}\n"
    html = (
        '<div style="font-family:system-ui,sans-serif;max-width:480px;color:#1a1a1a">'
        f"<p>{intro}</p>"
        '<p style="font-size:28px;letter-spacing:6px;font-weight:600;'
        f'font-family:ui-monospace,monospace">{code}</p>'
        f'<p style="color:#666;font-size:13px">{_FOOTER}</p>'
        f'<p style="color:#666;font-size:13px">Birr AI · {settings.SITE_URL}</p>'
        "</div>"
    )
    send_mail(subject, text, settings.DEFAULT_FROM_EMAIL, [email], html_message=html)
