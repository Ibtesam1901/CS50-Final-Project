"""
Email delivery helper for NeighborGrid OTP verification & password reset.
Uses smtplib when MAIL_SERVER is configured; otherwise logs OTPs to console for dev/testing.
Never logs OTPs when MAIL_SERVER is set.
"""

import os
import smtplib
from email.message import EmailMessage


def send_otp_email(to_email, otp_code, purpose="verify_email"):
    """
    Send a 6-digit OTP to `to_email`.
    Returns True on success (or dev console fallback), False on SMTP failure.
    """
    mail_server = os.environ.get("MAIL_SERVER", "").strip()
    mail_port = int(os.environ.get("MAIL_PORT", "587"))
    mail_username = os.environ.get("MAIL_USERNAME", "").strip()
    mail_password = os.environ.get("MAIL_PASSWORD", "")
    mail_from = os.environ.get("MAIL_FROM", mail_username or "noreply@neighborgrid.in").strip()

    if purpose == "reset_password":
        subject = "NeighborGrid - Password Reset Code"
        body = (
            f"Namaste,\n\n"
            f"Your NeighborGrid password reset code is: {otp_code}\n\n"
            f"This code expires in 10 minutes. If you did not request a password reset, "
            f"please ignore this email.\n\n"
            f"- NeighborGrid (Davangere Mohalla)"
        )
    else:
        subject = "NeighborGrid - Verify Your Email"
        body = (
            f"Swagat hai!\n\n"
            f"Your NeighborGrid email verification code is: {otp_code}\n\n"
            f"This code expires in 10 minutes.\n\n"
            f"- NeighborGrid (Davangere Mohalla)"
        )

    if not mail_server:
        # Development / test mode: log to console
        print(f"[DEV MAILER] To: {to_email} | Purpose: {purpose} | OTP: {otp_code}")
        return True

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = mail_from
    msg["To"] = to_email
    msg.set_content(body)

    try:
        with smtplib.SMTP(mail_server, mail_port, timeout=10) as server:
            server.starttls()
            if mail_username and mail_password:
                server.login(mail_username, mail_password)
            server.send_message(msg)
        return True
    except Exception as exc:
        # Never log the OTP code when MAIL_SERVER is set
        print(f"[MAILER ERROR] Failed to send {purpose} email to {to_email}: {exc}")
        return False
